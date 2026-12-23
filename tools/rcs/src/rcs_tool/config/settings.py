"""load_config: rcs.toml, read strictly (unknown keys refused), with defaults for what's missing.

The engine command is an argv list so tests can point it at a fake gmcli
(`[python, fake_gmcli.py]`) with that fake's own hash. The last item is the file
whose SHA-256 must match `sha256`. Items starting with "." are paths relative to
tools/rcs (the default is per platform, engine_defaults).

The owner agent's `[agent]` table and `owner.idle_reset_h` are left over from
before texts went to main (spec 7.6): an old rcs.toml with them still loads,
and they're ignored with one warning per process in the log.
"""

import logging
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from rcs_tool.config.engine_defaults import (
    DEFAULT_ENGINE_COMMAND,
    PINNED_GMCLI_SHA256,
)
from rcs_tool.config.notify_settings import NOTIFY_KEYS, NotifySettings, parse_notify
from rcs_tool.config.paths import TOOL_ROOT
from rcs_tool.config.send_settings import SEND_KEYS, SendSettings, parse_send
from rcs_tool.config.values import ConfigError, read_number, read_table, refuse_unknown

log = logging.getLogger(__name__)

DEFAULT_TIMEOUT_S = 30.0
DEFAULT_POLL_INTERVAL_S = 20.0
DEFAULT_ALERT_MAX_AGE_H = 24.0
DEFAULT_MAX_REPLIES_PER_HOUR = 60
DEFAULT_PENDING_ECHO_TIMEOUT_S = 60.0
DEFAULT_FAILED_HASH_TTL_H = 24.0
DEFAULT_JOB_TTL_H = 12.0
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
E164_PATTERN = re.compile(r"^\+[1-9][0-9]{6,14}$")
# (low, high) bounds for each number key.
TIMEOUT_RANGE_S = (1.0, 600.0)
POLL_RANGE_S = (1.0, 3600.0)
ALERT_AGE_RANGE_H = (1.0, 24.0 * 30)
REPLIES_RANGE = (1.0, 600.0)
ECHO_TIMEOUT_RANGE_S = (5.0, 600.0)
FAILED_TTL_RANGE_H = (1.0, 24.0 * 7)
JOB_TTL_RANGE_H = (0.1, 24.0 * 7)
_ENGINE_KEYS = frozenset({"command", "sha256", "timeout_s"})
_DAEMON_KEYS = frozenset({"poll_interval_s", "alert_max_age_h"})
_OWNER_KEYS = frozenset(
    {
        "numbers",
        "max_replies_per_hour",
        "pending_echo_timeout_s",
        "failed_hash_ttl_h",
        "job_ttl_h",
        "fast_aliases",
    }
)
_TOP_KEYS = frozenset({"engine", "daemon", "owner", "notify", "send"})
# Left over from the owner agent: still loads, ignored with a warning.
IGNORED_TOP_KEY = "agent"
IGNORED_OWNER_KEY = "idle_reset_h"
# Ignored keys already warned about: load_config runs often, the warning once per process.
_warned_keys: set[str] = set()


@dataclass(frozen=True)
class EngineSettings:
    """How to run gmcli.

    Attributes:
        command: argv prefix, paths already resolved; the last item is the hashed file.
        sha256: The expected SHA-256 of command[-1], lowercase hex.
        timeout_s: The most a query may take.
    """

    command: tuple[str, ...]
    sha256: str
    timeout_s: float = DEFAULT_TIMEOUT_S


@dataclass(frozen=True)
class DaemonSettings:
    """The watcher's timing.

    Attributes:
        poll_interval_s: Seconds between archive polls.
        alert_max_age_h: Rows older than this never alert (history and backfill).
    """

    poll_interval_s: float = DEFAULT_POLL_INTERVAL_S
    alert_max_age_h: float = DEFAULT_ALERT_MAX_AGE_H


@dataclass(frozen=True)
class OwnerSettings:
    """The owner channel (DESIGN.md 9 and 11.1). The channel id itself is in .state/owner.json.

    Attributes:
        numbers: The owner's own numbers (E.164). `rcs owner set-channel` refuses a
            conversation with any other number in it. Empty means no channel can be set.
        max_replies_per_hour: Loop backstop: the most posts the daemon makes to the channel.
        pending_echo_timeout_s: A ledger send with no echo after this is failed.
        failed_hash_ttl_h: How long a failed send's text hash stays refused.
        job_ttl_h: How long a text's job id lets main reply (rcs_notify reply=True).
        fast_aliases: Extra phrase -> built-in fast command phrase. Strings only here;
            rcs_tool.fast refuses targets that aren't built-ins when the daemon starts.
    """

    numbers: tuple[str, ...] = ()
    max_replies_per_hour: int = DEFAULT_MAX_REPLIES_PER_HOUR
    pending_echo_timeout_s: float = DEFAULT_PENDING_ECHO_TIMEOUT_S
    failed_hash_ttl_h: float = DEFAULT_FAILED_HASH_TTL_H
    job_ttl_h: float = DEFAULT_JOB_TTL_H
    fast_aliases: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class RcsConfig:
    """All of rcs.toml."""

    engine: EngineSettings
    daemon: DaemonSettings
    owner: OwnerSettings = OwnerSettings()
    notify: NotifySettings = NotifySettings()
    send: SendSettings = SendSettings()


def load_config(path: Path, tool_root: Path = TOOL_ROOT) -> RcsConfig:
    """Read rcs.toml, or the defaults when the file doesn't exist.

    Args:
        path: The rcs.toml file.
        tool_root: What "."-relative command items resolve against.

    Returns:
        The validated config.

    Raises:
        ConfigError: The file can't be parsed, has an unknown key or a bad value.
    """
    raw: dict = {}
    if path.exists():
        try:
            raw = tomllib.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
            raise ConfigError(f"can't read {path.name}: {error}") from error
    _drop_ignored(raw)
    refuse_unknown(raw, _TOP_KEYS, "")
    engine_raw = read_table(raw, "engine", _ENGINE_KEYS)
    daemon_raw = read_table(raw, "daemon", _DAEMON_KEYS)
    owner_raw = read_table(raw, "owner", _OWNER_KEYS)
    notify_raw = read_table(raw, "notify", NOTIFY_KEYS)
    send_raw = read_table(raw, "send", SEND_KEYS)
    return RcsConfig(
        engine=EngineSettings(
            command=_command(engine_raw.get("command", list(DEFAULT_ENGINE_COMMAND)), tool_root),
            sha256=_sha256(engine_raw.get("sha256", PINNED_GMCLI_SHA256)),
            timeout_s=read_number(engine_raw, "timeout_s", DEFAULT_TIMEOUT_S, TIMEOUT_RANGE_S),
        ),
        daemon=DaemonSettings(
            poll_interval_s=read_number(
                daemon_raw, "poll_interval_s", DEFAULT_POLL_INTERVAL_S, POLL_RANGE_S
            ),
            alert_max_age_h=read_number(
                daemon_raw, "alert_max_age_h", DEFAULT_ALERT_MAX_AGE_H, ALERT_AGE_RANGE_H
            ),
        ),
        owner=_owner(owner_raw),
        notify=parse_notify(notify_raw),
        send=parse_send(send_raw),
    )


def _owner(table: dict) -> OwnerSettings:
    numbers = table.get("numbers", [])
    if not isinstance(numbers, list) or not all(
        isinstance(n, str) and E164_PATTERN.fullmatch(n) for n in numbers
    ):
        raise ConfigError('owner.numbers must be a list of E.164 numbers like "+15555550100"')
    replies = read_number(
        table, "max_replies_per_hour", DEFAULT_MAX_REPLIES_PER_HOUR, REPLIES_RANGE
    )
    return OwnerSettings(
        numbers=tuple(numbers),
        max_replies_per_hour=int(replies),
        pending_echo_timeout_s=read_number(
            table, "pending_echo_timeout_s", DEFAULT_PENDING_ECHO_TIMEOUT_S, ECHO_TIMEOUT_RANGE_S
        ),
        failed_hash_ttl_h=read_number(
            table, "failed_hash_ttl_h", DEFAULT_FAILED_HASH_TTL_H, FAILED_TTL_RANGE_H
        ),
        job_ttl_h=read_number(table, "job_ttl_h", DEFAULT_JOB_TTL_H, JOB_TTL_RANGE_H),
        fast_aliases=_aliases(table.get("fast_aliases", {})),
    )


def _aliases(value: object) -> dict[str, str]:
    if not isinstance(value, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in value.items()
    ):
        raise ConfigError(
            'owner.fast_aliases must be a table of strings, like "lights out" = "good night"'
        )
    return dict(value)


def _drop_ignored(raw: dict) -> None:
    """Remove the owner agent's old keys from `raw`, warning once per process for each found."""
    if raw.pop(IGNORED_TOP_KEY, None) is not None:
        _warn_once(f"[{IGNORED_TOP_KEY}]")
    owner = raw.get("owner")
    if isinstance(owner, dict) and owner.pop(IGNORED_OWNER_KEY, None) is not None:
        _warn_once(f"owner.{IGNORED_OWNER_KEY}")


def _warn_once(key: str) -> None:
    """Log that the ignored `key` is ignored, the first time this process sees it."""
    if key not in _warned_keys:
        _warned_keys.add(key)
        log.warning("rcs.toml %s is ignored: texts go to main now", key)


def _command(value: object, tool_root: Path) -> tuple[str, ...]:
    if not isinstance(value, list) or not value or not all(isinstance(v, str) for v in value):
        raise ConfigError("engine.command must be a non-empty list of strings")
    return tuple(str(tool_root / item) if item.startswith(".") else item for item in value)


def _sha256(value: object) -> str:
    if not isinstance(value, str) or not SHA256_PATTERN.fullmatch(value):
        raise ConfigError("engine.sha256 must be 64 lowercase hex characters")
    return value
