"""Background service: ends room runs that are past their time (daemon.rooms.RoomRuns.sweep).

Starting it also makes the service, which cleans up after an earlier daemon before any op is
served.
"""

import asyncio
import logging
from typing import TYPE_CHECKING

from claude_sessions.daemon.events import EventBus
from claude_sessions.daemon.rooms import RoomRuns, room_runs

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

SWEEP_S = 5.0


def start(bus: EventBus, manager: "SessionManager") -> asyncio.Task[None]:
    """Recover the earlier daemon's runs, then sweep every SWEEP_S."""
    return asyncio.create_task(run(room_runs(manager)))


async def run(runs: RoomRuns) -> None:
    """Sweep until cancelled; a failed sweep is logged."""
    while True:
        await asyncio.sleep(SWEEP_S)
        try:
            await runs.sweep()
        except Exception:
            logger.exception("Sweeping the room runs failed")
