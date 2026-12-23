"""The timers file: per-timer pause and time overrides the owner sets with `schedules`.

Lives at `.state/timers.json`, written by the CLI (`schedules pause|resume|set`) and read
by the daemon at every slot. It is state, not config: config.toml stays the defaults.
Pure file handling; no daemon imports.
"""

import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from trading_desk.config import ConfigError, check_clock

TIMERS_FILE_NAME = "timers.json"
# The timers' ids (the CLI's schedule ids and the decision triggers' names).
TIMER_IDS = ("premarket", "eod", "research")
# Each timer's name as the schedules list shows it.
TIMER_NAMES = {
    "premarket": "Pre-market decision run",
    "eod": "End-of-day decision run",
    "research": "Pre-market research",
}
FILE_VERSION = 1
# A time as the file and `set --when` take it: exactly HH:MM ([0-9], not \d, which also
# matches other scripts' digits); check_clock then checks the ranges.
CLOCK_SHAPE = re.compile(r"[0-9]{2}:[0-9]{2}")


class TimersFileError(ValueError):
    """The timers file exists but can't be read (the message says why and how to fix it)."""


@dataclass(frozen=True)
class TimerOverride:
    """One timer's overrides: is_paused skips its runs; time ("HH:MM", New York) replaces
    config.toml's, and None keeps the config's; set_at is when `set` last moved the time
    (aware), so the daemon can drop a slot the move left in the past (None: never)."""

    is_paused: bool = False
    time: str | None = None
    set_at: datetime | None = None


@dataclass(frozen=True)
class Overrides:
    """Every timer's overrides."""

    timers: Mapping[str, TimerOverride] = field(default_factory=dict)

    def get(self, timer_id: str) -> TimerOverride:
        """The timer's overrides, or the defaults (not paused, config time)."""
        return self.timers.get(timer_id, TimerOverride())


def load_overrides(state_dir: Path) -> Overrides:
    """Read `.state/timers.json`; a missing file gives no overrides.

    Raises:
        TimersFileError: The file isn't JSON, has the wrong shape, an unknown timer id or
            a bad time.
    """
    path = state_dir / TIMERS_FILE_NAME
    if not path.exists():
        return Overrides()
    try:
        return _parse(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError, ConfigError) as error:
        raise TimersFileError(f"{path} can't be read: {error}; fix or delete it") from error


def save_override(state_dir: Path, timer_id: str, change: TimerOverride) -> Overrides:
    """Replace one timer's overrides; returns the result.

    Written atomically (a temp file in the same folder, then os.replace) so the daemon
    never reads half a file. Creates the folder when missing.

    Raises:
        TimersFileError: The existing file can't be read (nothing is written).
    """
    saved = Overrides({**load_overrides(state_dir).timers, timer_id: change})
    state_dir.mkdir(parents=True, exist_ok=True)
    body = {
        "version": FILE_VERSION,
        "timers": {
            name: {
                "paused": item.is_paused,
                "time": item.time,
                "set_at": item.set_at.isoformat() if item.set_at else None,
            }
            for name, item in saved.timers.items()
        },
    }
    path = state_dir / TIMERS_FILE_NAME
    temp = path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(body, indent=2), encoding="utf-8")
    os.replace(temp, path)
    return saved


def _parse(data: object) -> Overrides:
    """The file's JSON as Overrides; raises ValueError/KeyError/TypeError on a bad shape."""
    if not isinstance(data, dict) or not isinstance(data.get("timers"), dict):
        raise ValueError("expected an object with a 'timers' object")
    timers: dict[str, TimerOverride] = {}
    for name, item in data["timers"].items():
        if name not in TIMER_IDS:
            raise ValueError(f"unknown timer {name!r}")
        paused, at, stamp = item["paused"], item["time"], item.get("set_at")
        if not isinstance(paused, bool):
            raise ValueError(f"{name}: 'paused' must be true or false")
        if at is not None and not (isinstance(at, str) and CLOCK_SHAPE.fullmatch(at)):
            raise ValueError(f"{name}: time must be HH:MM, got {at!r}")
        set_at = datetime.fromisoformat(stamp) if stamp else None
        if set_at is not None and set_at.tzinfo is None:
            raise ValueError(f"{name}: set_at needs a time zone offset")
        timers[name] = TimerOverride(paused, None if at is None else check_clock(at, name), set_at)
    return Overrides(timers)
