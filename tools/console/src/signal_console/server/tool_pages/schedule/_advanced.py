"""The page's Advanced facts: the scheduler's caps, and which allowed commands items use.

Caps come from `tools/scheduler/config.toml`, else `config.example.toml`; a missing file,
key or unreadable TOML falls back to the defaults below (with a warning for the last two).
"""

import logging
import tomllib
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

CONFIG_PATH = "tools/scheduler/config.toml"
EXAMPLE_PATH = "tools/scheduler/config.example.toml"
DEFAULT_GLOBAL_RUNS_PER_HOUR = 30
DEFAULT_MIN_INTERVAL_MINUTES = 5
DEFAULT_CATCHUP_HOURS = 12
DEFAULT_FIVE_HOUR_PCT = 90
DEFAULT_WEEKLY_PCT = 90
# Each cap: its name in the page, its (table, key) in the TOML, and its default.
CAPS = (
    ("global_runs_per_hour", "limits", "global_runs_per_hour", DEFAULT_GLOBAL_RUNS_PER_HOUR),
    ("min_interval_minutes", "limits", "min_interval_minutes", DEFAULT_MIN_INTERVAL_MINUTES),
    ("catchup_hours", "daemon", "catchup_hours", DEFAULT_CATCHUP_HOURS),
    ("five_hour_pct", "usage", "five_hour_pct", DEFAULT_FIVE_HOUR_PCT),
    ("weekly_pct", "usage", "weekly_pct", DEFAULT_WEEKLY_PCT),
)


def _read_toml(repo_root: Path) -> dict[str, Any]:
    for relative in (CONFIG_PATH, EXAMPLE_PATH):
        try:
            with (repo_root / relative).open("rb") as handle:
                return tomllib.load(handle)
        except FileNotFoundError:
            continue
        except (OSError, tomllib.TOMLDecodeError) as error:
            log.warning("couldn't read %s (%s); using the default caps", relative, error)
            return {}
    return {}


def read_caps(repo_root: Path) -> dict[str, int]:
    """The five caps as numbers; any that can't be read take their default."""
    table = _read_toml(repo_root)
    caps = {}
    for name, section, key, default in CAPS:
        value = table.get(section, {}).get(key) if isinstance(table.get(section), dict) else None
        if value is None or isinstance(value, bool) or not isinstance(value, int):
            if value is not None:
                log.warning("%s.%s in the scheduler config isn't a whole number", section, key)
            value = default
        caps[name] = value
    return caps


def used_by(items: list[dict]) -> dict[str, int]:
    """How many items run each allowed command (`tool_command` actions, by command name)."""
    counts: dict[str, int] = {}
    for item in items:
        action = item.get("action")
        if isinstance(action, dict) and action.get("kind") == "tool_command":
            command = str(action.get("command"))
            counts[command] = counts.get(command, 0) + 1
    return counts


def advanced_payload(
    commands_read: dict[str, Any], items: list[dict] | None, caps: dict[str, int]
) -> dict[str, Any]:
    """The Advanced part: the commands read, `used_by` (empty when the list failed), the caps."""
    return {
        "commands": commands_read["commands"],
        "state": commands_read["state"],
        "approved_at": commands_read["approved_at"],
        "error": commands_read["error"],
        "tool_clis": commands_read["tool_clis"],
        "used_by": used_by(items or []),
        "caps": caps,
        "config_path": CONFIG_PATH,
    }
