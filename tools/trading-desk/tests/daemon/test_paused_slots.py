"""The schedule timer under the timers file: a paused slot is skipped (the summary still goes)
and a moved time is the one the timer waits for."""

import asyncio
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from trading_desk.daemon.scheduled import schedule_loop
from trading_desk.daemon.scheduled.timers import _next_run
from trading_desk.timers import TimerOverride, save_override

NY = ZoneInfo("America/New_York")


def _ny(day: int, hour: int, minute: int = 0) -> datetime:
    """A December 2026 New York time (Dec 7 is a Monday)."""
    return datetime(2026, 12, day, hour, minute, tzinfo=NY)


def _run_loop(desk, asleep_from: datetime, woke_at: datetime) -> None:
    """One pass of the schedule loop: the readings before the nap are asleep_from, then
    woke_at, as in test_schedule.py."""
    times = iter([asleep_from] * 4)
    desk.clock = lambda: next(times, woke_at)

    async def run() -> None:
        stop = asyncio.Event()
        stop.set()  # the next nap returns at once, ending the loop
        await schedule_loop(desk, stop)

    asyncio.run(run())


def test_paused_eod_runs_no_cycle_but_the_summary_goes(make_desk, timers_dir: Path) -> None:
    save_override(timers_dir, "eod", TimerOverride(is_paused=True))
    desk = make_desk([[]])
    _run_loop(desk, _ny(7, 10), _ny(7, 16, 16))
    assert desk.decide.calls == 0
    assert [text for text in desk.notifier.texts if "skipped" in text] == []
    assert any("Daily summary" in text for text in desk.notifier.texts)


def test_a_paused_missed_run_gets_no_asleep_text(make_desk, timers_dir: Path) -> None:
    # Asleep through both runs with pre-market paused: eod is skipped (30+ min late) and
    # texted, but the paused pre-market gets no "skipped (PC asleep)" text.
    save_override(timers_dir, "premarket", TimerOverride(is_paused=True))
    desk = make_desk([[]])
    _run_loop(desk, _ny(7, 6), _ny(7, 17))
    assert "skipped premarket run (PC asleep)" not in desk.notifier.texts


@pytest.mark.parametrize(
    ("override", "clock", "expected"),
    [
        # Moved to 12:00 (set at 07:00): the new time is the slot.
        (TimerOverride(time="12:00", set_at=_ny(7, 7)), _ny(7, 8), _ny(7, 12)),
        # Moved to 07:30 at 08:00: already past, so it isn't a slot today (eod is next).
        (TimerOverride(time="07:30", set_at=_ny(7, 8)), _ny(7, 8, 1), _ny(7, 16, 15)),
        # A set_at in the future (a skewed clock) is ignored: the config's 09:00 stays.
        (TimerOverride(time="09:00", set_at=_ny(8, 20)), _ny(7, 8), _ny(7, 9)),
        # Only the moved timer's slots drop: pre-market moved to 12:00 at 16:40 loses its
        # 12:00 slot, but the unmoved eod slot (16:15, also before 16:40) still counts.
        (TimerOverride(time="12:00", set_at=_ny(7, 16, 40)), _ny(7, 16, 50), _ny(7, 16, 15)),
    ],
)
def test_the_next_slot_follows_a_moved_time(
    make_desk, timers_dir: Path, override: TimerOverride, clock: datetime, expected: datetime
) -> None:
    desk = make_desk([[]])
    desk.clock = lambda: clock
    save_override(timers_dir, "premarket", override)
    assert _next_run(desk, _ny(7, 6)) == expected
