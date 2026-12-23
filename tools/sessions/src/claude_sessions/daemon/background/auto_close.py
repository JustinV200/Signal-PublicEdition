"""Background service: closes finished managers that have sat inactive (daemon.auto_close).

Every TICK_S it reads `[auto_close] inactive_hours` from sessions.toml again, so a change on
the console needs no restart; 0 turns closing off, while old closed folders are still pruned.
A bad setting or any failed pass is logged and the loop goes on; nothing here can stop the
daemon.
"""

import asyncio
import logging
from typing import TYPE_CHECKING

from claude_sessions.config import SettingsError, load_auto_close_hours
from claude_sessions.daemon.auto_close import SECONDS_PER_HOUR, AutoCloser
from claude_sessions.daemon.events import EventBus

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

TICK_S = 300.0


def start(bus: EventBus, manager: "SessionManager") -> asyncio.Task[None]:
    """Start the loop.

    Args:
        bus: Unused; every service gets it.
        manager: The daemon's manager, whose tree the closer reads.
    """
    return asyncio.create_task(run(AutoCloser(manager)))


async def run(closer: AutoCloser, tick_s: float = TICK_S) -> None:
    """Tick every tick_s until cancelled."""
    while True:
        try:
            await closer.prune()  # With auto-close off too: closed folders still age.
            hours = load_auto_close_hours()
            if hours > 0:
                await closer.tick(hours * SECONDS_PER_HOUR)
        except SettingsError as error:
            logger.warning("Auto-close is paused: %s", error)
        except Exception:
            logger.exception("Auto-close pass failed")
        await asyncio.sleep(tick_s)
