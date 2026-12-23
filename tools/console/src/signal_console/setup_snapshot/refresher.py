"""The background timer that keeps the snapshot warm (started with the console server)."""

import asyncio
import logging
from pathlib import Path

from signal_console.setup_snapshot.cache import StatusCache

REFRESH_EVERY_S = 300.0

log = logging.getLogger(__name__)


async def run_refresher(
    cache: StatusCache, state_file: Path, every_s: float = REFRESH_EVERY_S
) -> None:
    """Load the saved snapshot, then refresh it now (the warm-up) and every `every_s` seconds.

    A tick is skipped while a refresh is running. Runs until cancelled.
    """
    cache.attach_file(state_file)
    while True:
        if not cache.is_refreshing:
            try:
                await cache.refresh_quietly(None)
            except Exception:  # one bad tick must not end the console's gather
                log.exception("setup status refresh tick failed")
        await asyncio.sleep(every_s)
