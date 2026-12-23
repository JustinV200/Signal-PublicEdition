"""The scheduler's settings from config.toml, falling back to config.example.toml's values."""

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from signal_scheduler.paths import CONFIG_FILE, EXAMPLE_CONFIG_FILE

# An alias like "opus[1m]" or a full id like "claude-opus-5-5".
MODEL_NAME = re.compile(r"^[a-z0-9][a-z0-9.\-\[\]]{0,63}$")


@dataclass(frozen=True)
class Settings:
    """The tunable limits the validator, the history log and the daemon use."""

    global_runs_per_hour: int = 30
    min_interval_minutes: int = 5
    history_max_age_days: int = 90
    history_max_bytes: int = 2_000_000
    # A run missed while the daemon was off runs once at start if it's less late than this.
    catchup_hours: int = 12
    # The usage guard's limits; the sessions daemon's defaults (its usage_*_pct settings).
    usage_five_hour_pct: int = 90
    usage_weekly_pct: int = 90
    # The model for scheduled manager runs that don't pick their own ("default" = the daemon's).
    agent_model: str = "default"


def load_settings(config_file: Path | None = None) -> Settings:
    """Read the settings, using config.toml if it exists, else the shipped example.

    Args:
        config_file: A file to read instead (tests).

    Returns:
        The settings; any key missing from the file keeps its default.

    Raises:
        ValueError: The file isn't valid TOML or a value isn't a positive whole number.
    """
    path = config_file or (CONFIG_FILE if CONFIG_FILE.exists() else EXAMPLE_CONFIG_FILE)
    if not path.exists():
        return Settings()
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"{path} isn't valid TOML: {error}") from error
    limits = data.get("limits", {})
    history = data.get("history", {})
    daemon = data.get("daemon", {})
    usage = data.get("usage", {})
    agents = data.get("agents", {})
    defaults = Settings()
    return Settings(
        global_runs_per_hour=_positive(limits, "global_runs_per_hour", defaults),
        min_interval_minutes=_positive(limits, "min_interval_minutes", defaults),
        history_max_age_days=_positive(history, "max_age_days", defaults, "history_"),
        history_max_bytes=_positive(history, "max_bytes", defaults, "history_"),
        catchup_hours=_positive(daemon, "catchup_hours", defaults),
        usage_five_hour_pct=_positive(usage, "five_hour_pct", defaults, "usage_", 100),
        usage_weekly_pct=_positive(usage, "weekly_pct", defaults, "usage_", 100),
        agent_model=_model_name(agents, defaults),
    )


def _model_name(table: dict, defaults: Settings) -> str:
    value = table.get("model", defaults.agent_model)
    if not isinstance(value, str) or not MODEL_NAME.match(value):
        raise ValueError(f"config agents.model must be a model name like sonnet, not {value!r}")
    return value


def _positive(
    table: dict, key: str, defaults: Settings, prefix: str = "", most: int | None = None
) -> int:
    value = table.get(key, getattr(defaults, prefix + key))
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"config {key} must be a whole number of 1 or more, not {value!r}")
    if most is not None and value > most:
        raise ValueError(f"config {key} must be {most} or less, not {value!r}")
    return value
