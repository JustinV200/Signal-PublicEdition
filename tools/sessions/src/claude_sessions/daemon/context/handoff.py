"""Clearing an agent through a handoff doc (spec 7.1, 7.2; refdocs/agents/handoff.md).

The agent is asked to write its handoff as its reply, so it works for every
role (main may not use Write). The daemon saves the reply under
`<state>/handoffs/`, clears the conversation (a fresh Claude session in the
same process, so the agent keeps its id, parent and children) and sends the
fresh session a prompt to read the doc and continue.

write_handoff() is the first half, also used to move an agent to another source
(daemon.lifecycle.switch).
"""

import asyncio
import re
import time
from pathlib import Path
from typing import Any

from claude_sessions.daemon.context.notes import doc_in_prompt
from claude_sessions.daemon.events import EventBus, Subscription
from claude_sessions.daemon.session import (
    Control,
    Hold,
    ManagedSession,
    SessionError,
    SessionRecord,
)
from claude_sessions.models import Source, source_of

HANDOFFS_DIR_NAME = "handoffs"
HANDOFF_TIME_FORMAT = "%Y%m%d-%H%M%S"
# What an agent id may hold, so it can't make a doc's path leave the handoffs folder.
AGENT_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]+")
IDLE_STATE = "idle"
DROPPED_STATE = "dropped"
# Turn states after which a turn has ended (anything else: still running).
_ENDED_STATES = frozenset({IDLE_STATE, "error", "stopped"})

# daemon.lifecycle knows a not-yet-cleared transcript by these words, so agents running now
# must still match after an update: change the rest of the request, not this.
HANDOFF_REQUEST_START = "Your conversation is about to be cleared to free your context."
HANDOFF_REQUEST = (
    f"{HANDOFF_REQUEST_START} Reply with a handoff "
    "doc for your successor, and nothing else: the daemon saves your reply as the doc. "
    "Use the template in refdocs/agents/handoff.md: Goal, Done so far, In progress, Next steps, "
    "Decisions and gotchas, Key files. Don't write any file yourself and don't stop "
    "anything that is running."
)


def doc_path(state_dir: Path, record: SessionRecord, now: float) -> Path:
    """handoff_path() for `record`'s agent: a private one's docs stay in its private folder,
    which the backup skips and which goes when the agent does."""
    folder = state_dir / "private" / record.id if record.is_private else state_dir
    return handoff_path(folder, record.id, now)


def handoff_path(state_dir: Path, agent_id: str, now: float) -> Path:
    """Where an agent's handoff doc goes, e.g. `<state>/handoffs/s-1a2b3c4d-20261215-0930.md`.

    Args:
        state_dir: The daemon's state folder.
        agent_id: The agent being cleared.
        now: The time, seconds since the epoch (local time in the name).

    Returns:
        The path; nothing is written.

    Raises:
        SessionError: agent_id isn't a plain id, so it could point outside the handoffs folder.
    """
    if not AGENT_ID_PATTERN.fullmatch(agent_id):
        raise SessionError(f"Agent id {agent_id!r} can't name a handoff doc.")
    stamp = time.strftime(HANDOFF_TIME_FORMAT, time.localtime(now))
    return state_dir / HANDOFFS_DIR_NAME / f"{agent_id}-{stamp}.md"


def resume_prompt(path: Path) -> str:
    """The first prompt of the fresh session after a clear.

    Args:
        path: The saved handoff doc.
    """
    return (
        f"Your conversation was cleared. Read your handoff doc at {path} and "
        "continue the task from it."
    )


def cleared_prompt(model: str | None, path: Path, doc: str) -> str:
    """resume_prompt for Claude, which reads the file; the doc's text for any other."""
    if source_of(model) is Source.CLAUDE:
        return resume_prompt(path)
    return f"Your conversation was cleared. {doc_in_prompt(doc)}"


async def clear_through_handoff(session: ManagedSession, bus: EventBus, path: Path) -> None:
    """Ask for a handoff, save it to path, clear the agent and send it the resume prompt.

    Returns once the clear's turn has ended. The record's last_handoff is set
    once the clear is sent; the clear's turn end resets its compaction count
    and context use (session/reader.py). Nothing is cleared or changed when
    the handoff turn fails. The handoff turn ends without a "finished" note.

    Args:
        session: The agent to clear; must be live and controllable.
        bus: The event bus its reply arrives on.
        path: Where to save the doc (handoff_path).

    Raises:
        SessionError: The agent isn't live or can't be cleared, its handoff turn
            didn't finish with a reply, or the clear couldn't be sent or failed.
        OSError: The doc couldn't be written.
    """
    agent_id = session.record.id
    session.require_control()
    doc = await write_handoff(session, bus, path, HANDOFF_REQUEST)
    if not doc:
        raise SessionError(f"Agent {agent_id} didn't write a handoff; it wasn't cleared.")
    # Subscribed before sending, so the clear's turn end can't pass unseen.
    subscription = bus.subscribe(f"handoff-{agent_id}")
    try:
        prompt = cleared_prompt(session.record.model, path, doc)
        cleared = await session.control(Control.CLEAR, prompt)
        session.record.last_handoff = str(path)
        # Waited for, so the caller (the keeper) holds off until the counters are reset.
        end_state, _ = await _turn_end(subscription, agent_id, cleared.turn_id)
        if end_state != IDLE_STATE:
            raise SessionError(f"Agent {agent_id}'s clear ended {end_state}.")
    finally:
        subscription.close()


async def write_handoff(
    session: ManagedSession,
    bus: EventBus,
    path: Path,
    request: str,
    hold: Hold | None = None,
) -> str:
    """Ask the agent for a handoff in a quiet turn and save its reply to path.

    Args:
        session: The agent; must be live.
        bus: The event bus its reply arrives on.
        path: Where to save the doc (handoff_path).
        request: What to ask it.
        hold: The switch asking, if one is. The saved file then starts with two lines
            naming the old model and conversation; they aren't in the returned text.

    Returns:
        The reply, or "" (nothing written) when the turn didn't end well with one.

    Raises:
        SessionError: The request couldn't be sent, or the turn was lost track of.
        OSError: The doc couldn't be written.
    """
    agent_id = session.record.id
    # Subscribed before sending, so the turn's end can't pass unseen.
    subscription = bus.subscribe(f"handoff-{agent_id}")
    try:
        sent = await session.send(request, is_quiet=True, hold=hold)
        end_state, doc = await _turn_end(subscription, agent_id, sent.turn_id)
    finally:
        subscription.close()
    if end_state != IDLE_STATE or not doc:
        return ""
    head = ""
    if hold is not None:
        head = (
            f"Old model: {hold.from_label}\n"
            f"Old conversation: {session.record.claude_session_id}\n\n"
        )
    await asyncio.to_thread(_write_doc, path, head + doc)
    return doc


async def _turn_end(subscription: Subscription, agent_id: str, turn_id: str) -> tuple[str, str]:
    """How one turn ended, and the whole text of its reply.

    Returns:
        The end state ("idle", "error", "stopped", or "dropped" when it never
        left the queue) and its reply's text ("" when it wrote none).

    Raises:
        SessionError: The bus dropped the subscription before the turn ended.
    """
    # Keyed by (message id, part): a whole message replaces an earlier form of itself.
    parts: dict[tuple[Any, Any], str] = {}
    async for event in subscription:
        if event.get("agent") != agent_id:
            continue
        if event["type"] == "dropped" and turn_id in event["turn_ids"]:
            return DROPPED_STATE, ""
        if event["turn_id"] != turn_id:
            continue
        if event["type"] == "message" and not event["interrupted"]:
            parts[(event["message_id"], event["part"])] = event["text"]
        elif event["type"] == "state" and event["state"] in _ENDED_STATES:
            return event["state"], "\n\n".join(parts.values())
    raise SessionError(f"Lost track of agent {agent_id}'s turn {turn_id}; check its context.")


def _write_doc(path: Path, doc: str) -> None:
    """Write the handoff doc, creating the handoffs folder when needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # "replace": a lone surrogate would leave an empty doc and the agent never cleared.
    path.write_text(doc.rstrip() + "\n", encoding="utf-8", errors="replace")
