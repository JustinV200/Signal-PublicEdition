"""Waiting for a scheduled time in short naps, and noticing when the PC slept meanwhile.

Used by the schedule and research timers (timers.py); `nap` is also the sleep every other
daemon timer uses (loops.py).
"""

import asyncio
from collections.abc import Callable
from datetime import datetime

from trading_desk.daemon.cycles import Desk

# Longest single sleep while waiting for a scheduled run, so a PC waking from sleep
# notices the time within a minute.
MAX_NAP_SECONDS = 60
# A clock reading further ahead than a nap plus this slack means the PC slept.
SLEEP_SLACK_SECONDS = 30


async def nap(stop: asyncio.Event, seconds: float) -> bool:
    """Sleep up to seconds; True as soon as stop is set."""
    try:
        await asyncio.wait_for(stop.wait(), timeout=max(seconds, 0))
    except TimeoutError:
        return False
    return True


async def nap_until(
    desk: Desk, stop: asyncio.Event, when: Callable[[], datetime], since: datetime
) -> tuple[bool, bool]:
    """Sleep until when() in naps of at most MAX_NAP_SECONDS.

    when() is asked again after each nap, so a calendar that loads meanwhile (an early
    close moving the slot earlier) is caught on time.

    Args:
        since: A clock reading taken when the wait began (after any long work, so a slow
            decision cycle doesn't look like a sleep).

    Returns:
        (stopped, slept): stop was set; some clock reading was further past the last than
        a nap plus SLEEP_SLACK_SECONDS (the PC slept, as opposed to a slot that only moved).
    """
    slept = False
    seen = since
    while True:
        now = desk.clock()
        slept = slept or (now - seen).total_seconds() > MAX_NAP_SECONDS + SLEEP_SLACK_SECONDS
        seen = now
        if (left := (when() - now).total_seconds()) <= 0:
            return False, slept
        if await nap(stop, min(left, MAX_NAP_SECONDS)):
            return True, slept
