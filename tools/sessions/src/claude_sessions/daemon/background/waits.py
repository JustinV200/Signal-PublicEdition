"""Background service: keeps the agent waits in step with the scheduler (spec 7.18, D14).

At start, then every REFRESH_S, the wait registry drops waits whose scheduler item is gone
(an orphan) or has run (daemon.waits.WaitRegistry.refresh), so the tree shows only open
waits, and tells an agent whose wait ended undelivered. With no open or
forgotten waits a refresh costs nothing.
"""

import asyncio
import logging
from typing import TYPE_CHECKING

from claude_sessions.daemon.events import EventBus
from claude_sessions.daemon.session import SessionError
from claude_sessions.daemon.waits import TellAgent, WaitRegistry

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

REFRESH_S = 60.0


def start(bus: EventBus, manager: "SessionManager") -> asyncio.Task[None] | None:
    """Start refreshing the waits, or nothing in a daemon built without them.

    Args:
        bus: Unused; every service gets it.
        manager: The daemon's agents, holding the wait registry.

    Returns:
        The refresh task, or None.
    """
    try:
        waits = manager.waits
    except SessionError:
        return None
    return asyncio.create_task(run(waits, manager.send))


async def run(waits: WaitRegistry, tell: TellAgent) -> None:
    """Refresh at once, then every REFRESH_S, until cancelled; a failed refresh is logged."""
    while True:
        try:
            await waits.refresh(tell)
        except Exception:
            # One bad answer from the scheduler mustn't end the service; the next try may work.
            logger.exception("Refreshing the agent waits failed")
        await asyncio.sleep(REFRESH_S)
