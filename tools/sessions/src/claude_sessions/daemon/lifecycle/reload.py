"""Reloading agents after a tool switch: a fresh process per agent, same id and place (D4).

Backs the `reload_tools` op. Main and every manager are stopped and resumed from
their own transcript, so the new process reads the current MCP config and drops a
server that was switched off. An idle agent reloads at once. A busy one (turn
running, prompts queued, or a background subagent still running) reloads once
that ends, since stopping it earlier would drop queued prompts and kill the
subagents. Adopted sessions are left alone: they may be open in VS Code.

With a repo, only agents working in that folder are marked, and each reloads at its
next prompt (send_after_reload), with that prompt: no extra paid turn.
"""

import asyncio
import logging
import os
from typing import TYPE_CHECKING, Any

from claude_sessions.daemon.session import (
    AgentRole,
    ManagedSession,
    SessionError,
    SessionState,
    refuse_unlaunchable,
    sent_status,
    session_status,
)
from claude_sessions.daemon.tree import REGISTRY
from claude_sessions.daemon.tree.subagents import STATE_RUNNING

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

RELOAD_PROMPT = "Your tools were reloaded. No action needed; reply in one line."
BUSY_POLL_S = 0.5
# Only the daemon's own agents reload; adopted sessions keep their process.
RELOADABLE_ROLES = frozenset({AgentRole.MAIN, AgentRole.MANAGER})
# Agent id -> its pending deferred reload; keeps the task referenced and stops duplicates.
_deferred: dict[str, "asyncio.Task[None]"] = {}
# Agent ids whose next prompt reloads them first (a repo-scoped reload_tools).
_pending: set[str] = set()


async def reload_agents(
    manager: "SessionManager", poll_s: float = BUSY_POLL_S, repo: str | None = None
) -> dict[str, Any]:
    """Reload every live main and manager; busy ones follow when their turn ends.

    Args:
        manager: The daemon's agents.
        poll_s: How often a busy agent is checked for being idle.
        repo: When set, only agents in that folder, each at its next prompt (not now).

    Returns:
        reloaded (ids restarted now), deferred (busy ids that reload at turn end),
        skipped ({id, reason} for adopted or not running agents) and failed
        ({id, error} for agents whose resume was refused), pending (ids marked to
        reload at their next prompt; only with repo).
    """
    result: dict[str, Any] = {
        "reloaded": [],
        "deferred": [],
        "skipped": [],
        "failed": [],
        "pending": [],
    }
    for summary in manager.list():
        session = manager.session(summary["id"])
        agent_id = session.record.id
        if session.record.is_private:  # It has no Signal tools to reload.
            result["skipped"].append({"id": agent_id, "reason": "private job, left as is"})
        elif session.record.role not in RELOADABLE_ROLES:
            result["skipped"].append({"id": agent_id, "reason": "adopted session, left as is"})
        elif not session.is_live and session.hold is None:
            result["skipped"].append({"id": agent_id, "reason": "not running"})
        elif repo is not None:
            if _same_folder(session.record.repo_path, repo):
                _pending.add(agent_id)
                result["pending"].append(agent_id)
            else:
                result["skipped"].append({"id": agent_id, "reason": "another repo"})
        elif is_idle(session):
            await _reload_into(manager, agent_id, result)
        else:
            _defer(manager, agent_id, poll_s)
            result["deferred"].append(agent_id)
    return result


def _same_folder(first: str, second: str) -> bool:
    """True when both paths name the same folder (case and links resolved)."""
    return os.path.normcase(os.path.realpath(first)) == os.path.normcase(os.path.realpath(second))


async def send_after_reload(
    manager: "SessionManager", agent_id: str, prompt: str, interrupt: bool
) -> dict[str, Any] | None:
    """Reload a marked agent with this prompt as its first turn; None when nothing is due.

    A busy agent keeps its flag, and its queued prompts run in the old process; the
    reload waits for a send that finds it idle. When its model can no longer be launched,
    it isn't stopped: the old process takes the prompt and keeps the flag, and the reason
    comes back as "not_reloaded" and as a note on the agent.

    Raises:
        SessionError: The stop or resume failed (the agent can be resumed by hand).
    """
    session = manager.session(agent_id)
    if agent_id not in _pending or interrupt or not session.is_live or not is_idle(session):
        return None
    try:
        refuse_unlaunchable(manager.adapter, session.record.model)
    except SessionError as error:
        sent = await session.send(prompt)
        reason = f"Its tools weren't reloaded: {error}"
        manager.publish(agent_id, None, "note", {"text": reason, "priority": "low"})
        return {**sent_status(session, sent), "not_reloaded": reason}
    _pending.discard(agent_id)
    try:
        await session.stop()
        await manager.resume(agent_id, prompt)
    except SessionError as error:
        raise SessionError(
            f"Reloading {agent_id} for its new tools failed: {error}; resume it to continue."
        ) from error
    # Throttled mode may hold the resumed agent back; its prompt then waits in its queue.
    turn_id = session.next_turn_id if session.waits_turn else session.turn_id
    return {**session_status(session, 0), "turn_id": turn_id, "queued": session.waits_turn}


def is_idle(session: ManagedSession) -> bool:
    """True when nothing runs, waits or switches, so a stop drops no prompt and kills no
    subagent."""
    return (
        session.hold is None
        and session.record.state is SessionState.IDLE
        and session.queued_count == 0
        and not has_running_subagent(session)
    )


def has_running_subagent(session: ManagedSession) -> bool:
    """True while a background subagent of the agent still runs (a stop would kill it).

    Only one heard from since this process was launched: one killed with an earlier process
    is never marked finished and would read as running for ever.
    """
    return any(
        node["state"] == STATE_RUNNING and node["seen_at"] >= session.launched_at
        for node in REGISTRY.nodes(session)
    )


async def _reload_into(manager: "SessionManager", agent_id: str, result: dict[str, Any]) -> None:
    """Stop and resume one agent, recording the outcome in result.

    One whose model can no longer be launched is left running, and keeps any mark.
    """
    try:
        session = manager.session(agent_id)
        refuse_unlaunchable(manager.adapter, session.record.model)  # Before the stop.
        _pending.discard(agent_id)  # a reload now makes any earlier mark moot
        await session.stop()
        await manager.resume(agent_id, RELOAD_PROMPT)
    except SessionError as error:
        result["failed"].append({"id": agent_id, "error": str(error)})
        return
    result["reloaded"].append(agent_id)


def _defer(manager: "SessionManager", agent_id: str, poll_s: float) -> None:
    """Reload the agent in the background once it is idle."""
    if agent_id in _deferred:
        return  # An earlier reload_tools call is already waiting for this agent.
    task = asyncio.create_task(_reload_when_idle(manager, agent_id, poll_s))
    _deferred[agent_id] = task
    task.add_done_callback(lambda _: _deferred.pop(agent_id, None))


async def _reload_when_idle(manager: "SessionManager", agent_id: str, poll_s: float) -> None:
    """Wait for the agent to be idle, then reload it (gives up if it died).

    Runs as a background task, so any failure is logged here, never left unretrieved.
    """
    try:
        session = manager.session(agent_id)
        while (session.is_live or session.hold is not None) and not is_idle(session):
            await asyncio.sleep(poll_s)
        if not session.is_live:
            return
        result: dict[str, Any] = {"failed": [], "reloaded": []}
        await _reload_into(manager, agent_id, result)
        for failure in result["failed"]:
            logger.warning("Deferred reload of %s failed: %s", agent_id, failure["error"])
    except Exception:
        logger.exception("Deferred reload of %s failed", agent_id)
