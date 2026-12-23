"""Settings for every part of the sessions tool, with defaults and environment overrides.

All tunables live here: where repos are searched for, the daemon and voice-hub
addresses, the state folder, the approval and question timeouts, the context thresholds and main's
restart limit. `load_settings` reads
the `SESSIONS_*` environment variables and validates them, so a bad value
fails at startup with a clear message instead of deep inside a command.
"""

import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from claude_sessions.config.paths import (
    DEFAULT_CONFIG_FILE,
    DEFAULT_DAEMON_PORT,
    DEFAULT_HUB_TOKEN_FILE,
    DEFAULT_STATE_DIR,
    REPO_ROOT,
)

LOOPBACK_HOST = "127.0.0.1"
DEFAULT_MAX_DEPTH = 4
# The audiohub voice hub's kernel server (tools/audiohub, `[ipc]` port).
DEFAULT_HUB_PORT = 8765
DEFAULT_APPROVAL_TIMEOUT_S = 120.0
# An unanswered question counts as skipped after this long (spec 7.5a, plan D8): longer than
# an approval's, since a skip only lets the agent carry on, and the owner may answer by text.
DEFAULT_QUESTION_TIMEOUT_S = 900.0
# Context management (spec 7.1, 7.2): main compacts at 50% context, a manager at 60%,
# and a manager that has already compacted this often is cleared through a handoff instead.
DEFAULT_MAIN_COMPACT_PCT = 50.0
DEFAULT_MANAGER_COMPACT_PCT = 60.0
DEFAULT_MAX_COMPACTIONS = 2
# Main's keeper (spec 7.1) gives up after this many restarts within the window; main stays stopped.
DEFAULT_MAIN_RESTART_LIMIT = 3
DEFAULT_MAIN_RESTART_WINDOW_S = 300.0
# Usage guard (spec 7.1): at or over these percentages of the 5-hour or weekly plan limit,
# create_manager refuses unless forced.
DEFAULT_USAGE_FIVE_HOUR_PCT = 90
DEFAULT_USAGE_WEEKLY_PCT = 90
# Auto-close: a manager with nothing open is closed after this many inactive hours (0 = off).
DEFAULT_AUTO_CLOSE_HOURS = 2.0
MAX_AUTO_CLOSE_HOURS = 168

# Environment overrides. Roots are separated by os.pathsep (";" on Windows, ":" on POSIX).
ENV_REPO_ROOTS = "SESSIONS_REPO_ROOTS"
ENV_MAX_DEPTH = "SESSIONS_MAX_DEPTH"
ENV_DAEMON_PORT = "SESSIONS_DAEMON_PORT"
ENV_HUB_PORT = "SESSIONS_HUB_PORT"
ENV_STATE_DIR = "SESSIONS_STATE_DIR"
ENV_USAGE_FIVE_HOUR_PCT = "SESSIONS_USAGE_FIVE_HOUR_PCT"
ENV_USAGE_WEEKLY_PCT = "SESSIONS_USAGE_WEEKLY_PCT"

MIN_PORT = 1
MAX_PORT = 65535
MAX_ALLOWED_DEPTH = 10
MAX_PERCENT = 100


class SettingsError(ValueError):
    """An environment override has a value the tool can't use."""


def _default_repo_roots() -> tuple[Path, ...]:
    """The folder that holds the Signal checkout; a worktree counts as its main checkout."""
    # Imported here: the models package imports this one.
    from claude_sessions.models.model_ceiling import main_checkout

    # A copy with no .git of its own (a zip) must not count as part of a repo around it.
    checkout = main_checkout(REPO_ROOT) if (REPO_ROOT / ".git").exists() else None
    return ((checkout or REPO_ROOT).parent,)


@dataclass(frozen=True)
class Settings:
    """Everything the tool's components are configured with.

    Attributes:
        repo_roots: Folders searched for git repos.
        max_depth: How many folder levels below a root are searched (root = 0).
        daemon_host: Loopback address the daemon listens on.
        daemon_port: The daemon's TCP port.
        hub_host: Loopback address of the audiohub voice hub.
        hub_port: The voice hub's kernel port.
        hub_token_file: Where the voice hub publishes the token its kernel requires.
        state_dir: Folder for sessions.json and the daemon log.
        approval_timeout_s: How long an approval dialog waits before denying.
        question_timeout_s: How long an agent's question waits before it counts as skipped.
        main_compact_pct: Context use (percent) at which main is compacted.
        manager_compact_pct: Context use (percent) at which a manager is compacted.
        max_compactions: Compactions a manager gets before the next one becomes a clear.
        main_restart_limit: Restarts of a crashed main allowed within main_restart_window_s.
        main_restart_window_s: The window, in seconds, those restarts are counted over.
        usage_five_hour_pct: 5-hour window percent at or over which new managers are refused.
        usage_weekly_pct: Weekly window percent at or over which new managers are refused.
    """

    repo_roots: tuple[Path, ...] = field(default_factory=_default_repo_roots)
    max_depth: int = DEFAULT_MAX_DEPTH
    daemon_host: str = LOOPBACK_HOST
    daemon_port: int = DEFAULT_DAEMON_PORT
    hub_host: str = LOOPBACK_HOST
    hub_port: int = DEFAULT_HUB_PORT
    hub_token_file: Path = field(default=DEFAULT_HUB_TOKEN_FILE)
    state_dir: Path = field(default=DEFAULT_STATE_DIR)
    approval_timeout_s: float = DEFAULT_APPROVAL_TIMEOUT_S
    question_timeout_s: float = DEFAULT_QUESTION_TIMEOUT_S
    main_compact_pct: float = DEFAULT_MAIN_COMPACT_PCT
    manager_compact_pct: float = DEFAULT_MANAGER_COMPACT_PCT
    max_compactions: int = DEFAULT_MAX_COMPACTIONS
    main_restart_limit: int = DEFAULT_MAIN_RESTART_LIMIT
    main_restart_window_s: float = DEFAULT_MAIN_RESTART_WINDOW_S
    usage_five_hour_pct: int = DEFAULT_USAGE_FIVE_HOUR_PCT
    usage_weekly_pct: int = DEFAULT_USAGE_WEEKLY_PCT


def load_settings(environ: Mapping[str, str] | None = None) -> Settings:
    """Build Settings from the defaults plus any `SESSIONS_*` environment overrides.

    Args:
        environ: Environment to read (default: os.environ).

    Returns:
        The validated settings.

    Raises:
        SettingsError: An override is empty, not a number, or out of range.
    """
    env = os.environ if environ is None else environ
    defaults = Settings()
    return Settings(
        repo_roots=_roots(env.get(ENV_REPO_ROOTS), defaults.repo_roots),
        max_depth=_int(env, ENV_MAX_DEPTH, defaults.max_depth, 0, MAX_ALLOWED_DEPTH),
        daemon_port=_int(env, ENV_DAEMON_PORT, defaults.daemon_port, MIN_PORT, MAX_PORT),
        hub_port=_int(env, ENV_HUB_PORT, defaults.hub_port, MIN_PORT, MAX_PORT),
        state_dir=Path(env[ENV_STATE_DIR]) if env.get(ENV_STATE_DIR) else defaults.state_dir,
        usage_five_hour_pct=_int(
            env, ENV_USAGE_FIVE_HOUR_PCT, defaults.usage_five_hour_pct, 1, MAX_PERCENT
        ),
        usage_weekly_pct=_int(env, ENV_USAGE_WEEKLY_PCT, defaults.usage_weekly_pct, 1, MAX_PERCENT),
    )


def _roots(raw: str | None, default: tuple[Path, ...]) -> tuple[Path, ...]:
    """Parse an os.pathsep-separated root list, or return the default when unset."""
    if raw is None:
        return default
    roots = tuple(Path(part.strip()) for part in raw.split(os.pathsep) if part.strip())
    if not roots:
        raise SettingsError(f"{ENV_REPO_ROOTS} is set but names no folders")
    return roots


def _int(env: Mapping[str, str], name: str, default: int, low: int, high: int) -> int:
    """Read an integer override within [low, high], or return the default when unset."""
    raw = env.get(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError as error:
        raise SettingsError(f"{name} must be a whole number, got {raw!r}") from error
    if not low <= value <= high:
        raise SettingsError(f"{name} must be between {low} and {high}, got {value}")
    return value


def load_auto_close_hours(config_file: Path = DEFAULT_CONFIG_FILE) -> float:
    """Hours a manager may sit inactive before the daemon closes it (0 turns it off).

    Read from `[auto_close] inactive_hours` in sessions.toml. Kept apart from load_settings
    so a bad file only pauses auto-close; the CLI, `sessions land` and the daemon's start
    never read it.

    Args:
        config_file: The sessions.toml to read; a missing file or key gives the default.

    Raises:
        SettingsError: Not valid TOML, a section that isn't a table, or a value that isn't
            a number between 0 and 168.
    """
    if not config_file.is_file():
        return DEFAULT_AUTO_CLOSE_HOURS
    try:
        data = tomllib.loads(config_file.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise SettingsError(f"{config_file.name} isn't valid TOML: {error}") from error
    section = data.get("auto_close", {})
    if not isinstance(section, dict):
        raise SettingsError("sessions.toml auto_close must be a table")
    value = section.get("inactive_hours", DEFAULT_AUTO_CLOSE_HOURS)
    if isinstance(value, bool) or not isinstance(value, int | float):
        value = -1  # Not a number: fails the range check below with the one message.
    if not 0 <= value <= MAX_AUTO_CLOSE_HOURS:
        raise SettingsError(
            f"sessions.toml auto_close.inactive_hours must be between 0 and {MAX_AUTO_CLOSE_HOURS}"
        )
    return float(value)
