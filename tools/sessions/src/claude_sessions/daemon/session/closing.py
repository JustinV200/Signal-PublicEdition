"""close_quietly: closing an agent process, with a time limit, used by the reader and by a
deliberate close."""

import asyncio
import logging

from claude_sessions.agents import AgentSession

logger = logging.getLogger(__name__)

# Long enough for the Claude SDK's own close: it waits for the CLI, then terminates, then kills it.
DISCONNECT_TIMEOUT_S = 25.0


async def close_quietly(agent: AgentSession, session_id: str, is_private: bool = False) -> None:
    """Close, logging (not raising) failures: the session is ending either way.

    Args:
        agent: The agent session to close.
        session_id: The managed id, for the log line.
        is_private: Keep the error's own words out of the log.
    """
    try:
        await asyncio.wait_for(agent.close(), DISCONNECT_TIMEOUT_S)
    except Exception:
        logger.error("Closing session %s failed", session_id, exc_info=not is_private)
