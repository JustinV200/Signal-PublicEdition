"""ContextKeeper: applies the context rules to live agents, and runs the compact and clear ops.

The context background service (daemon/background/context.py) feeds it every
bus event and installs it, so the ops can find it with running_keeper().
- A `ctx` event above the agent's threshold compacts it, or clears it through
  a handoff once a manager has compacted often enough (policy.py). Each
  compaction count gets at most one action, so one threshold crossing (a
  "band") never compacts twice while the first compact waits for its turn.
  A band opens again when that compact fails or the queue holding it is dropped.
- Agents that can't be controlled (adopted, still open in VS Code or a
  terminal) are left alone, and the ops refuse them before anything is sent. So is
  an agent that is switching models (daemon.lifecycle.switch).
- A `compacted` event (asked for, or the agent's own mid-turn compaction) is
  shown as a `note` event, so the chat says so (spec 7.1 edge cases).
"""

import asyncio
import logging
import time
from collections.abc import Coroutine
from pathlib import Path
from typing import TYPE_CHECKING, Any

from claude_sessions.config import Settings
from claude_sessions.daemon.context.handoff import clear_through_handoff, doc_path
from claude_sessions.daemon.context.policy import ContextAction, decide_action
from claude_sessions.daemon.events import EventBus
from claude_sessions.daemon.session import (
    SWITCHING_WORDS,
    Control,
    ManagedSession,
    SessionError,
    refuse_room_relaunch,
    sent_status,
    session_status,
)

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

NOTE_PRIORITY = "low"
# States that drop the agent's queue, and with it a compact waiting there.
_BROKEN_STATES = frozenset({"error", "stopped"})
_running: "ContextKeeper | None" = None


class ContextKeeper:
    """Context management for every agent of one daemon."""

    def __init__(self, bus: EventBus, manager: "SessionManager", settings: Settings) -> None:
        """Keep context for manager's agents.

        Args:
            bus: The event bus (notes are published on it; handoff replies read from it).
            manager: The daemon's agents.
            settings: The thresholds and the state folder (handoff docs go under it).
        """
        self._bus = bus
        self._manager = manager
        self._settings = settings
        # The compaction count each agent was last acted on at (one action per band).
        self._acted_at: dict[str, int] = {}
        self._clearing: set[str] = set()
        self._tasks: set[asyncio.Task[None]] = set()

    def handle(self, event: dict[str, Any]) -> None:
        """React to one bus event: check `ctx` against the rules, note `compacted`.

        Args:
            event: A bus event, as EventBus.publish stamped it.
        """
        if event["type"] == "ctx":
            self._check(event["agent"])
        elif event["type"] == "compacted":
            self._note_compaction(event)
        elif event["type"] == "dropped" or event.get("state") in _BROKEN_STATES:
            # A compact waiting in the queue may be gone: let the band act again.
            self._acted_at.pop(event["agent"], None)

    async def compact(self, agent_id: str) -> dict[str, Any]:
        """Compact an agent now, or after its running turn (the compact op).

        Raises:
            SessionError: No such agent, it isn't live or can't be compacted (adopted
                and open elsewhere; nothing is queued), or the command couldn't be sent.
        """
        session = self._session(agent_id)
        return sent_status(session, await session.control(Control.COMPACT))

    def clear(self, agent_id: str) -> dict[str, Any]:
        """Start clearing an agent through a handoff (the clear op). Returns at once.

        The handoff turn can take minutes, longer than an op may; it runs in
        the background and a failure is published as a note.

        Returns:
            The agent's status plus `handoff`, the doc's path once written.

        Raises:
            SessionError: No such agent, it isn't live or can't be cleared (adopted and
                open elsewhere; nothing is sent or changed), or it is being cleared already.
        """
        session = self._session(agent_id)
        if session.hold is not None:
            raise SessionError(SWITCHING_WORDS)
        if not session.is_live:
            raise SessionError(f"Agent {agent_id} isn't running; resume it before clearing.")
        session.require_control()
        # A room run's cleared session would no longer be known as a room's.
        refuse_room_relaunch(session.record)
        if agent_id in self._clearing:
            raise SessionError(f"Agent {agent_id} is already being cleared.")
        path = self._start_clear(session)
        return {**session_status(session, 0), "handoff": str(path)}

    def is_clearing(self, agent_id: str) -> bool:
        """True while a clear of the agent is under way."""
        return agent_id in self._clearing

    def forget_band(self, agent_id: str) -> None:
        """Let the agent be compacted again: its conversation is new (a switch of models)."""
        self._acted_at.pop(agent_id, None)

    def _check(self, agent_id: str) -> None:
        """Compact or clear the agent when its context crossed its threshold."""
        try:
            session = self._session(agent_id)
        except SessionError:
            return  # Removed since the event was published.
        if session.hold is not None:
            return  # Switching models: its notes turn fills the context too.
        if not session.can_control:
            return  # Adopted and open elsewhere: its own UI manages its context.
        record = session.record
        action = decide_action(record.role, record.ctx_pct, record.compaction_count, self._settings)
        if action is ContextAction.NONE or agent_id in self._clearing:
            return  # A handoff turn fills the context too; its clear is already coming.
        if self._acted_at.get(agent_id) == record.compaction_count:
            return  # Already acted in this band; waiting for that compaction.
        if action is ContextAction.CLEAR:
            try:
                self._start_clear(session)
            except SessionError as error:
                logger.error("Can't clear agent %s: %s", agent_id, error)
            return
        self._acted_at[agent_id] = record.compaction_count
        self._spawn(agent_id, "compact", session.control(Control.COMPACT))

    def _start_clear(self, session: ManagedSession) -> Path:
        """Run clear_through_handoff in the background; returns the doc's path."""
        agent_id = session.record.id
        path = doc_path(self._settings.state_dir, session.record, time.time())
        self._clearing.add(agent_id)
        self._spawn(agent_id, "clear", clear_through_handoff(session, self._bus, path))
        return path

    def _note_compaction(self, event: dict[str, Any]) -> None:
        """Publish a note saying the agent's context was compacted, in the same turn."""
        before, after = event.get("pre_tokens"), event.get("post_tokens")
        text = f"Context compacted ({event['trigger']})"
        if before is not None and after is not None:
            text += f": {before:,} to {after:,} tokens"
        payload = {"text": text, "priority": NOTE_PRIORITY}
        self._bus.publish(event["agent"], event["turn_id"], "note", payload)

    def _spawn(self, agent_id: str, action: str, work: Coroutine[Any, Any, Any]) -> None:
        """Run work in the background; a failure is logged and published as a note."""
        task = asyncio.create_task(work, name=f"context-{action}-{agent_id}")
        self._tasks.add(task)
        task.add_done_callback(lambda done: self._finish(agent_id, action, done))

    def _finish(self, agent_id: str, action: str, task: asyncio.Task[Any]) -> None:
        """Forget a finished task and report its failure, if any."""
        self._tasks.discard(task)
        if action == "clear":
            self._clearing.discard(agent_id)
            # The compaction count starts again from 0, so so do the bands.
            self._acted_at.pop(agent_id, None)
        if task.cancelled() or task.exception() is None:
            return
        if action == "compact":
            self._acted_at.pop(agent_id, None)  # It never ran, so the band may try again.
        error = task.exception()
        # A private agent's error may quote its text; its note below is private already.
        is_private = agent_id in self._bus.private_ids
        logger.error("Couldn't %s agent %s", action, agent_id, exc_info=not is_private and error)
        payload = {"text": f"Couldn't {action} the context: {error}", "priority": "normal"}
        self._bus.publish(agent_id, None, "note", payload)

    def _session(self, agent_id: str) -> ManagedSession:
        """The agent's session, or SessionError."""
        return self._manager.session(agent_id)


def is_clearing(agent_id: str) -> bool:
    """True while the running keeper clears the agent (False when no keeper runs)."""
    return _running is not None and _running.is_clearing(agent_id)


def forget_band(agent_id: str) -> None:
    """ContextKeeper.forget_band on the running keeper; nothing when none runs."""
    if _running is not None:
        _running.forget_band(agent_id)


def install_keeper(keeper: ContextKeeper | None) -> None:
    """Make keeper the one the compact and clear ops use (None: context management stopped).

    Args:
        keeper: The running keeper, or None.
    """
    global _running
    _running = keeper


def running_keeper() -> ContextKeeper:
    """The keeper the context service installed.

    Raises:
        SessionError: Context management isn't running in this daemon.
    """
    if _running is None:
        raise SessionError("Context management isn't running in this daemon.")
    return _running
