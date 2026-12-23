"""Stopping the commands a thread still has running.

turn/interrupt ends the turn but leaves its command running (measured, sandboxed and
escalated), so Signal asks Codex to end the thread's terminals too, and closes Codex when
that can't be confirmed.
"""

import logging

from claude_sessions.agents.agent_process import close_process
from claude_sessions.agents.codex.words import MAY_STILL_RUN, NOT_CLEANED
from claude_sessions.agents.jsonrpc import JsonRpcError, JsonRpcPeer, PeerClosed
from claude_sessions.daemon.session.errors import SessionError

logger = logging.getLogger(__name__)

CLEAN_TIMEOUT_S = 10.0


async def stop_commands(
    peer: JsonRpcPeer, thread_id: str, agent_id: str, control_timeout_s: float
) -> str | None:
    """End every command of the thread. None when Codex confirmed it, else Codex was
    closed and this says so.
    """
    timeout_s = min(CLEAN_TIMEOUT_S, control_timeout_s)
    try:
        await peer.call("thread/backgroundTerminals/clean", {"threadId": thread_id}, timeout_s)
        return None
    except (PeerClosed, JsonRpcError, TimeoutError) as error:
        logger.warning("Agent %s: its commands weren't stopped: %r", agent_id, error)
    try:
        await close_process(peer, agent_id)
    except SessionError:
        logger.exception("Couldn't close agent %s completely", agent_id)
        return MAY_STILL_RUN
    return NOT_CLEANED
