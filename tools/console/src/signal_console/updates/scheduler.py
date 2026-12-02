"""Check for updates when the server starts and every 6 hours after (spec 7.2), public only."""

import asyncio
import logging

from signal_console.updates.service import UpdateService

# spec 14: a constant, since the console has no config file to hold `[updates] check_hours`.
CHECK_INTERVAL_S = 6 * 60 * 60

log = logging.getLogger(__name__)


async def run_update_checks(service: UpdateService, interval_s: float = CHECK_INTERVAL_S) -> None:
    """Run until cancelled: a check now, then one every `interval_s`. Returns at once when
    this isn't the public edition. A failed check is logged and retried next time."""
    if not service.is_available():
        return
    while True:
        try:
            await asyncio.to_thread(service.check)
        except Exception:
            log.exception("The update check broke unexpectedly")
        await asyncio.sleep(interval_s)
