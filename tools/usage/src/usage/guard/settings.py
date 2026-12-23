"""The usage guard's settings, read from tools/usage/usage.toml.

A missing file gives the defaults. A bad value falls back to that key's
default and is reported in `settings_problem` (shown by `usage check`), never
raised: the guard must still answer.
"""

import math
import tomllib
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from usage.paths import TOOL_ROOT

SETTINGS_FILE: Path = TOOL_ROOT / "usage.toml"
DEFAULT_PAUSE_WHEN_UNKNOWN = True
DEFAULT_DAILY_COST_USD = 150.0
DEFAULT_FRESH_MINUTES = 30
DEFAULT_CLAUDE_PATH = "claude"
DEFAULT_POLL_MINUTES = 5
MAX_DAILY_COST_USD = 10000.0
MIN_FRESH_MINUTES = 5
MAX_FRESH_MINUTES = 240
MAX_POLL_MINUTES = 60


@dataclass(frozen=True)
class GuardSettings:
    """What `usage check` decides by; `settings_problem` says what fell back to a default."""

    pause_when_unknown: bool = DEFAULT_PAUSE_WHEN_UNKNOWN
    daily_cost_usd: float = DEFAULT_DAILY_COST_USD
    fresh_minutes: int = DEFAULT_FRESH_MINUTES
    claude_path: str = DEFAULT_CLAUDE_PATH
    poll_minutes: int = DEFAULT_POLL_MINUTES
    settings_problem: str | None = None


def load_guard_settings(path: Path = SETTINGS_FILE) -> GuardSettings:
    """The guard settings from `path`; defaults for a missing file or a bad value. Never raises."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return GuardSettings()
    except (OSError, ValueError) as error:  # ValueError covers TOML and decode errors
        return GuardSettings(settings_problem=f"{path.name} couldn't be read ({error})")
    guard, poll = _table(data, "guard"), _table(data, "poll")
    problems: list[str] = []
    values = GuardSettings(
        pause_when_unknown=_pick(
            guard, "guard.pause_when_unknown", DEFAULT_PAUSE_WHEN_UNKNOWN, problems, _is_bool
        ),
        daily_cost_usd=float(
            _pick(guard, "guard.daily_cost_usd", DEFAULT_DAILY_COST_USD, problems, _is_budget)
        ),
        fresh_minutes=_pick(
            guard, "guard.fresh_minutes", DEFAULT_FRESH_MINUTES, problems, _is_minutes
        ),
        claude_path=_pick(poll, "poll.claude_path", DEFAULT_CLAUDE_PATH, problems, _is_text),
        poll_minutes=_pick(poll, "poll.poll_minutes", DEFAULT_POLL_MINUTES, problems, _is_poll),
    )
    problem = "; ".join(problems) or None
    return replace(values, settings_problem=problem)


def _table(data: dict[str, Any], name: str) -> dict[str, Any]:
    table = data.get(name)
    return table if isinstance(table, dict) else {}


def _pick(table: dict[str, Any], dotted: str, default: Any, problems: list[str], is_valid) -> Any:
    """The table's value for `dotted`'s last part if valid, else `default` and a problem note."""
    key = dotted.split(".")[1]
    if key not in table:
        return default
    if not is_valid(table[key]):
        problems.append(f"{dotted} is not valid, using {default!r}")
        return default
    return table[key]


def _is_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def _is_bool(value: object) -> bool:
    return isinstance(value, bool)


def _is_budget(value: object) -> bool:
    return _is_number(value) and 0 <= value <= MAX_DAILY_COST_USD


def _is_minutes(value: object) -> bool:
    return isinstance(value, int) and MIN_FRESH_MINUTES <= value <= MAX_FRESH_MINUTES


def _is_poll(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= MAX_POLL_MINUTES


def _is_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())
