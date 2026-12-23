"""Schedule math: the next pre-market/EOD run and the triage interval (New York time); and
scheduled runs: late ones skipped, the summary goes once."""

import asyncio
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from trading_desk.broker import BrokerNetworkError
from trading_desk.config import Cadences
from trading_desk.daemon.market_calendar import (
    RETRY_AFTER,
    MarketCalendar,
    parse_calendar,
    refresh_calendar,
)
from trading_desk.daemon.schedule import (
    is_past_eod,
    is_regular_hours,
    next_decision,
    triage_seconds,
)
from trading_desk.daemon.scheduled import naps, schedule_loop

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
    # The readings before the nap (loop start, calendar refresh: two when it fails, nap
    # start) are asleep_from; every later one is woke_at, as when the PC wakes from sleep.
    times = iter([asleep_from] * 4)
    desk.clock = lambda: next(times, woke_at)

    async def run() -> None:
        stop = asyncio.Event()
        stop.set()  # the next nap returns at once, ending the loop
        await schedule_loop(desk, stop)

    asyncio.run(run())
    assert desk.decide.calls == cycles
    others = [text for text in desk.notifier.texts if "Daily summary" not in text]
    assert others == [f"skipped {trigger} run (PC asleep)" for trigger in skipped]
    assert len(desk.notifier.texts) - len(others) == summaries


def _row(day: str, close: str = "16:00") -> dict:
    return {"date": day, "open": "09:30", "close": close}


# Oct 26 2026 to Jan 21 2027 as Alpaca lists it (refresh_calendar also fetches past
# days): weekdays only, no Nov 26, Dec 25 (Christmas, a Friday), Jan 1 or Jan 18; Dec 24
# closes at 13:00.
HOLIDAYS = {date(2026, 11, 26), date(2026, 12, 25), date(2027, 1, 1), date(2027, 1, 18)}
ROWS = [
    _row(day.isoformat(), "13:00" if day == date(2026, 12, 24) else "16:00")
    for day in (date(2026, 10, 26) + timedelta(days=n) for n in range(88))
    if day.weekday() < 5 and day not in HOLIDAYS
]


def _desk_with_calendar(make_desk):
    desk = make_desk([[]])
    desk.clock = lambda: _ny(7, 6)
    desk.brokers["aggressive"].api.calendar = ROWS
    asyncio.run(refresh_calendar(desk))
    return desk


def test_holiday_skipped_and_early_close_used(make_desk):
    calendar = _desk_with_calendar(make_desk).calendar
    cadences = Cadences()
    # Thursday evening -> the Friday holiday and the weekend are skipped: Monday Dec 28.
    assert next_decision(_ny(24, 17), cadences, calendar) == (
        _ny(28, 9).astimezone(UTC),
        "premarket",
    )
    assert not is_regular_hours(_ny(25, 12), calendar)
    # Early close: the EOD run keeps its 15 min gap after the 13:00 close, the open
    # hours and the triage cut end at 13:00.
    assert next_decision(_ny(24, 10), cadences, calendar) == (
        _ny(24, 13, 15).astimezone(UTC),
        "eod",
    )
    assert triage_seconds(_ny(24, 12, 59), cadences, calendar) == 60
    assert is_past_eod(_ny(24, 13, 20), cadences, calendar)
    assert not is_past_eod(_ny(24, 13, 10), cadences, calendar)


def test_calendar_failure_falls_back_to_weekdays(make_desk, caplog):
    desk = make_desk([[]])
    now = [_ny(7, 6)]
    desk.clock = lambda: now[0]
    api = desk.brokers["aggressive"].api
    api.calendar_error = BrokerNetworkError("no answer")
    asyncio.run(refresh_calendar(desk))
    assert desk.calendar is None
    assert desk.calendar_retry_at is not None
    assert "using weekdays-only" in caplog.text
    # Without a calendar the holiday runs, like the weekend-only behaviour before.
    assert next_decision(_ny(24, 17), Cadences(), desk.calendar)[0] == _ny(25, 9).astimezone(UTC)
    # The retry gate: nothing is fetched before RETRY_AFTER; after it, a fixed API loads.
    api.calendar_error, api.calendar = None, ROWS
    asyncio.run(refresh_calendar(desk))
    assert desk.calendar is None
    now[0] += RETRY_AFTER
    asyncio.run(refresh_calendar(desk))
    assert desk.calendar is not None
    assert desk.calendar_retry_at is None


def _run_with_late_calendar(desk, monkeypatch, start, load_at, cycle_seconds=0) -> None:
    """Run the schedule loop from `start` with no calendar. Each nap moves the clock on by
    the nap (no sleep); at `load_at` the calendar loads, as when a failed fetch recovers.
    Each decision cycle takes `cycle_seconds` of clock time."""
    now = [start]
    decide = desk.decide

    async def slow_decide(pack, packet_id):
        now[0] += timedelta(seconds=cycle_seconds)
        return await decide(pack, packet_id)

    desk.decide = slow_decide
    calendar = parse_calendar(ROWS, date(2026, 12, 7), date(2027, 1, 21))
    stop = asyncio.Event()
    desk.clock = lambda: now[0]

    async def fake_nap(_stop, seconds):
        now[0] += timedelta(seconds=seconds)
        was_stopped = stop.is_set()
        if now[0] >= load_at:
            desk.calendar = calendar
            stop.set()  # this nap goes on; the next one ends the loop
        return was_stopped

    monkeypatch.setattr(naps, "nap", fake_nap)
    desk.brokers["aggressive"].api.calendar_error = BrokerNetworkError("no answer")
    asyncio.run(schedule_loop(desk, stop))


def test_calendar_loaded_during_nap_drops_a_holiday_run(make_desk, monkeypatch):
    desk = make_desk([[]])
    inner = desk.decide
    # Without a calendar the next slot is Christmas 9:00; once loaded, that day is closed.
    _run_with_late_calendar(desk, monkeypatch, _ny(25, 8, 55), _ny(25, 8, 59))
    assert inner.calls == 0
    assert desk.notifier.texts == []


def test_calendar_loaded_late_runs_the_early_eod_without_an_asleep_text(make_desk, monkeypatch):
    desk = make_desk([[], []])
    # Dec 24 closes at 13:00 (EOD 13:15); the calendar only loads at 14:00, 45 min later,
    # with the clock running on normally: the run is late but the PC never slept. The 9:00
    # run took 5 min, which must not read as a clock jump either.
    inner = desk.decide
    _run_with_late_calendar(desk, monkeypatch, _ny(24, 8, 55), _ny(24, 14), cycle_seconds=300)
    assert inner.calls == 2
    assert not [text for text in desk.notifier.texts if "skipped" in text]


@pytest.mark.parametrize(
    "rows",
    [
        [],  # empty
        [_row("2026-12-09"), _row("2027-01-20")],  # a gap of weeks between sessions
        [_row("2026-12-09")],  # stops far short of the window end
        [*ROWS[:-1], {**ROWS[-1], "open": "17:00"}],  # opens after it closes
    ],
)
def test_bad_calendar_answers_are_rejected(rows):
    with pytest.raises(ValueError):
        parse_calendar(rows, date(2026, 12, 7), date(2027, 1, 21))


def test_schedule_math_survives_a_calendar_with_no_sessions_ahead():
    # Even a calendar that slipped past validation can't kill a timer: the search falls
    # back to weekdays rather than raising.
    calendar = MarketCalendar(date(2026, 12, 7), date(2027, 3, 1), {})
    assert next_decision(_ny(8, 6), Cadences(), calendar)[1] == "premarket"


def test_slow_failing_calendar_fetch_is_not_a_sleep(make_desk, monkeypatch):
    desk = make_desk([[]])
    inner = desk.decide
    now = [_ny(24, 8, 30)]
    desk.clock = lambda: now[0]
    # A calendar ending soon, so the loop refreshes it; the fetch takes 67 min, then fails.
    desk.calendar = parse_calendar(
        [row for row in ROWS if row["date"] <= "2026-12-28"], date(2026, 12, 7), date(2026, 12, 28)
    )
    api = desk.brokers["aggressive"].api

    def slow_failing_calendar(start, end):
        if _ny(24, 9) > now[0]:  # only the first fetch is slow (the retry layer repeats calls)
            now[0] += timedelta(seconds=4000)
        raise BrokerNetworkError("no answer")

    monkeypatch.setattr(api, "get_calendar", slow_failing_calendar)
    stop = asyncio.Event()

    async def fake_nap(_stop, seconds):
        now[0] += timedelta(seconds=seconds)
        was_stopped = stop.is_set()
        if now[0] >= _ny(24, 13, 20):
            stop.set()
        return was_stopped

    monkeypatch.setattr(naps, "nap", fake_nap)
    asyncio.run(schedule_loop(desk, stop))
    # The 9:00 run is stale by the time the fetch gives up (pre-market always skips, with
    # the neutral text); the 13:15 early-close EOD still runs.
    assert inner.calls == 1
    assert [text for text in desk.notifier.texts if "skipped" in text] == [
        "skipped premarket run (late)"
    ]
