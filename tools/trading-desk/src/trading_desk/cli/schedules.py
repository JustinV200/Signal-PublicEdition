"""`trading-desk schedules`: the tool schedules contract v2 (spec 7.18) for the daemon's timers.

Lists the pre-market and end-of-day decision runs and the research run with their next
times, in words, and what each can do. Pause, resume and set (the time, New York) are kept
in `.state/timers.json` for the daemon (schedule_edit.py); remove and run are refused with
the reason, since the timers are built into the desk (its `pause` and `resume` stop new
trades for a book, which is a different thing). The daemon keeps no record of past runs, so
`last_*` are null. Next times come from the same schedule math the daemon uses
(daemon/schedule.py), read from config.toml with the timers file's overrides on top. While
the daemon is off nothing fires, so every next_run is null then (one quick status call
tells). A paused timer has no next run either.
"""

import argparse
import json
import sys
from datetime import UTC, datetime

from trading_desk.agents.context import TRIGGER_EOD, TRIGGER_PREMARKET
from trading_desk.api import ApiClient, ApiClientError
from trading_desk.cli import schedule_edit
from trading_desk.cli.commands import EXIT_FAILED
from trading_desk.cli.schedule_edit import REMOVE_REFUSED, RUN_REFUSED
from trading_desk.config import DEFAULT_CONFIG_PATH, STATE_DIR, ConfigError, Settings, load_settings
from trading_desk.daemon.schedule import next_decision, next_research
from trading_desk.timers import (
    TIMER_NAMES,
    Overrides,
    TimersFileError,
    effective_cadences,
    effective_research_time,
    load_overrides,
)

PROBE_TIMEOUT_S = 0.5
CONTRACT_VERSION = 2
MARKET_ZONE = "America/New_York"


def _clock_words(clock: str) -> str:
    """ "16:15" as "4:15 PM"."""
    hour, minute = (int(part) for part in clock.split(":"))
    return f"{hour % 12 or 12}:{minute:02d} {'AM' if hour < 12 else 'PM'}"


def _row(schedule_id: str, clock: str, next_run: datetime | None, is_paused: bool) -> dict:
    """One contract v2 row: no history; it can pause and be edited, never removed or run."""
    return {
        "id": schedule_id,
        "name": TIMER_NAMES[schedule_id],
        "words": f"Trading days at {_clock_words(clock)} New York time",
        "next_run": None if is_paused or next_run is None else next_run.isoformat(),
        "last_run": None,
        "last_result": None,
        "last_detail": None,
        "paused": is_paused,
        "can_pause": True,
        "can_run_now": False,
        "can_remove": False,
        "can_edit": True,
        "when": {"kind": "time_of_day", "value": clock, "tz": MARKET_ZONE},
        "options": [],
        "why_not": {"pause": None, "run": RUN_REFUSED, "remove": REMOVE_REFUSED, "edit": None},
    }


def is_daemon_up() -> bool:
    """Whether the daemon answers its status call, within a short wait.

    Short because the page polls this: a stale api.json (the daemon was killed, so the file
    stayed) would otherwise cost Windows' ~2 s of refused-connect retries each time.
    """
    try:
        ApiClient(STATE_DIR).status(PROBE_TIMEOUT_S)
    except ApiClientError:  # includes DaemonNotRunningError
        return False
    return True


def schedules_json(
    settings: Settings, now: datetime, daemon_up: bool = True, overrides: Overrides | None = None
) -> dict:
    """The contract's answer for `settings` and the timers file's `overrides` at `now` (aware).

    With the daemon off nothing fires, so no row has a next_run.

    Next times skip weekends only: holidays come from Alpaca's calendar, which the daemon
    holds, so on a holiday a listed run may not actually happen.
    """
    overrides = overrides or Overrides()
    cadences = effective_cadences(settings.cadences, overrides)
    first, first_trigger = next_decision(now, cadences)
    second, second_trigger = next_decision(first, cadences)
    when = {first_trigger: first, second_trigger: second}
    clocks = {"premarket": cadences.premarket_time, "eod": cadences.eod_time}
    rows = [(TRIGGER_PREMARKET, when[TRIGGER_PREMARKET]), (TRIGGER_EOD, when[TRIGGER_EOD])]
    if settings.research.enabled:
        at = effective_research_time(settings.research, overrides)
        clocks["research"] = at
        rows.append(("research", next_research(now, at)))
    return {
        "version": CONTRACT_VERSION,
        "schedules": [
            _row(
                timer_id,
                clocks[timer_id],
                next_run if daemon_up else None,
                overrides.get(timer_id).is_paused,
            )
            for timer_id, next_run in rows
        ],
    }


def schedules(args: argparse.Namespace) -> int:
    """Print the contract's JSON, or do an action. Returns the exit code."""
    if args.action:
        return schedule_edit.run_action(args)
    try:
        settings = load_settings(DEFAULT_CONFIG_PATH)
        overrides = load_overrides(schedule_edit.TIMERS_DIR)
    except (ConfigError, TimersFileError) as error:
        print(f"trading-desk: {error}", file=sys.stderr)
        return EXIT_FAILED
    print(json.dumps(schedules_json(settings, datetime.now(UTC), is_daemon_up(), overrides)))
    return 0
