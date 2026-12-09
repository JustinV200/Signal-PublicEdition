"""Schedule math: the next pre-market/EOD run and the triage interval (New York time); and
scheduled runs: late ones skipped, the summary goes once."""

import asyncio
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from trading_desk.config import Cadences
from trading_desk.daemon.loops import _schedule_loop
from trading_desk.daemon.schedule import next_decision, triage_seconds

NY = ZoneInfo("America/New_York")


def _ny(day: int, hour: int, minute: int = 0) -> datetime:
    """A December 2026 New York time (Dec 4 is a Friday, Dec 7 a Monday, Dec 11 a Friday)."""
    return datetime(2026, 12, day, hour, minute, tzinfo=NY)


@pytest.mark.parametrize(
    ("now", "when", "trigger"),
    [
        (_ny(7, 6), _ny(7, 9), "premarket"),
        (_ny(7, 9), _ny(7, 16, 15), "eod"),  # strictly after: a run due now isn't repeated
        (_ny(7, 10), _ny(7, 16, 15), "eod"),  # a missed pre-market isn't made up
        (_ny(11, 17), _ny(14, 9), "premarket"),  # Friday evening -> Monday
        (_ny(12, 12), _ny(14, 9), "premarket"),  # Saturday
    ],
)
def test_next_decision(now, when, trigger):
    assert next_decision(now, Cadences()) == (when.astimezone(UTC), trigger)


@pytest.mark.parametrize(
    ("now", "seconds"),
    [
        (_ny(7, 9, 30), 300),
        (_ny(7, 15, 59), 60),  # cut at the close
        (_ny(7, 9, 10), 1200),  # overnight wait cut at the open
        (_ny(7, 16), 1800),
        (_ny(12, 12), 1800),
    ],
)
def test_triage_interval_market_hours_vs_overnight(now, seconds):
    assert triage_seconds(now, Cadences()) == seconds


@pytest.mark.parametrize(
    ("asleep_from", "woke_at", "cycles", "skipped", "summaries"),
    [
        (_ny(7, 6), _ny(7, 9, 1), 1, [], 0),  # a minute late still runs
        (_ny(7, 10), _ny(7, 16, 16), 1, [], 1),  # on-time EOD: cycle, then one summary
        (_ny(7, 6), _ny(7, 9, 31), 0, ["premarket"], 0),
        (_ny(7, 10), _ny(7, 16, 46), 0, ["eod"], 1),  # a skipped EOD run still summarizes
        # Asleep through both: both skipped, the summary goes anyway.
        (_ny(7, 6), _ny(7, 17), 0, ["premarket", "eod"], 1),
        # Premarket skipped, but the EOD run found 5 min late still runs, then summarizes.
        (_ny(7, 6), _ny(7, 16, 20), 1, ["premarket"], 1),
        # Several runs missed: the latest, still within 30 min, runs (Tue 9:00; Mon 16:15).
        (_ny(7, 8, 50), _ny(8, 9, 10), 1, ["premarket"], 0),
        (_ny(4, 15), _ny(7, 16, 20), 1, ["eod"], 1),
    ],
)
def test_scheduled_runs_late_ones_skipped_summary_goes_once(
    make_desk, asleep_from, woke_at, cycles, skipped, summaries
):
    desk = make_desk([[]])
    # The first reading schedules the next run after asleep_from; every later one is
    # woke_at, as when the PC wakes from sleep.
    times = iter([asleep_from])
    desk.clock = lambda: next(times, woke_at)

    async def run() -> None:
        stop = asyncio.Event()
        stop.set()  # the next nap returns at once, ending the loop
        await _schedule_loop(desk, stop)

    asyncio.run(run())
    assert desk.decide.calls == cycles
    others = [text for text in desk.notifier.texts if "Daily summary" not in text]
    assert others == [f"skipped {trigger} run (PC asleep)" for trigger in skipped]
    assert len(desk.notifier.texts) - len(others) == summaries
