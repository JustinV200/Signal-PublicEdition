"""At a daemon start, kill what the last daemon's non-Claude agents left running.

A crash can leave an agent's processes behind. They carry the agent's id in their
environment; only the ids in this daemon's own records are looked for.
"""

import asyncio
import logging
from collections.abc import Iterable

from claude_sessions.daemon.session import ManagedSession
from claude_sessions.models import Source, source_of
from claude_sessions.processes import kill_marked

logger = logging.getLogger(__name__)


async def kill_leftover_agents(sessions: Iterable[ManagedSession]) -> None:
    """Kill the processes still marked with a loaded non-Claude agent's id.

    Args:
        sessions: This state folder's agents, loaded and not yet launched.
    """
    ids = {s.record.id for s in sessions if source_of(s.record.model) is not Source.CLAUDE}
    if ids and not await asyncio.to_thread(kill_marked, ids):
        logger.warning("Processes of earlier agents are still alive: %s", ", ".join(sorted(ids)))
