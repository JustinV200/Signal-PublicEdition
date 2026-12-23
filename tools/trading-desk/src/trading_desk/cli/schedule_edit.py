"""`trading-desk schedules pause|resume|set|remove|run <id>`: the contract's actions (spec 7.18).

Pause, resume and set write the timers file (`.state/timers.json`, see `trading_desk.timers`),
which the daemon reads at every slot; with the daemon off they apply at its next start.
Remove and run are refused for every timer with the reason: the timers are built into the
desk, and the daemon has no per-timer run. Refusals exit 1 with the words on stderr and
nothing on stdout, the same words as the list's `why_not`.
"""

import argparse
import sys
from dataclasses import replace
from datetime import UTC, datetime

from trading_desk.cli.commands import EXIT_FAILED
from trading_desk.config import (
    DEFAULT_CONFIG_PATH,
    STATE_DIR,
    ConfigError,
    Settings,
    check_clock,
    load_settings,
)
from trading_desk.timers import (
    CLOCK_SHAPE,
    TIMER_IDS,
    TIMER_NAMES,
    TimersFileError,
    effective_cadences,
    effective_research_time,
    load_overrides,
    order_error,
    save_override,
)

# Where `.state/timers.json` lives; tests point it at a temp folder.
TIMERS_DIR = STATE_DIR
REMOVE_REFUSED = "trading-desk's timers are built into the desk; pause one to stop it"
RUN_REFUSED = "trading-desk can't run one timer on its own"
RESEARCH_OFF = "research is off in config.toml's [research] enabled"


def run_action(args: argparse.Namespace) -> int:
    """Do `args.action` on `args.schedule_id`. Returns the exit code (0 done, 1 refused)."""
    try:
        reason = _refusal(args)
        if reason is None:
            return _apply(args)
    except (ConfigError, TimersFileError, OSError) as error:  # OSError: the file or folder
        reason = str(error)
    print(f"trading-desk: {reason}", file=sys.stderr)
    return EXIT_FAILED


def _refusal(args: argparse.Namespace) -> str | None:
    """Why the action can't be done (words), or None. Raises ConfigError on a bad config."""
    if args.schedule_id not in TIMER_IDS:
        return f"no schedule {args.schedule_id!r}; the schedules are {', '.join(TIMER_IDS)}"
    if args.schedule_id == "research" and not load_settings(DEFAULT_CONFIG_PATH).research.enabled:
        return RESEARCH_OFF
    if args.action == "remove":
        return REMOVE_REFUSED
    if args.action == "run":
        return RUN_REFUSED
    return _set_refusal(args.schedule_id, args.when) if args.action == "set" else None


def _apply(args: argparse.Namespace) -> int:
    """Pause, resume or set (already known to be allowed); prints one line of words."""
    timer_id = args.schedule_id
    current = load_overrides(TIMERS_DIR).get(timer_id)
    name = TIMER_NAMES[timer_id]
    noun = name[0].lower() + name[1:]
    if args.action == "set":
        # set_at lets the daemon drop a slot the move left in the past (see its timers.py).
        change = replace(current, time=args.when, set_at=datetime.now(UTC))
        done = f"Moved the {noun} to {args.when}."
    else:
        is_paused = args.action == "pause"
        change = replace(current, is_paused=is_paused)
        done = f"{'Paused' if is_paused else 'Resumed'} the {noun}."
    save_override(TIMERS_DIR, timer_id, change)
    print(done)
    return 0


def _set_refusal(timer_id: str, when: str) -> str | None:
    """Why `when` can't be this timer's time (words), or None. Checks the shape, the clock
    and the research < pre-market < end-of-day order against the effective times."""
    shape = f"--when must be HH:MM (New York time), got {when!r}"
    if not CLOCK_SHAPE.fullmatch(when):
        return shape
    try:
        check_clock(when, "--when")
    except ConfigError:
        return shape
    settings: Settings = load_settings(DEFAULT_CONFIG_PATH)
    overrides = load_overrides(TIMERS_DIR)
    cadences = effective_cadences(settings.cadences, overrides)
    times = {
        "premarket": cadences.premarket_time,
        "eod": cadences.eod_time,
        "research": effective_research_time(settings.research, overrides),
    }
    times[timer_id] = when
    return order_error(timer_id, times, settings.research.enabled)
