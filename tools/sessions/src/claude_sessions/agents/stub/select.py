"""stub_requested: whether the daemon runs the stub agent instead of Claude Code.

Set SIGNAL_SESSIONS_STUB_AGENT=1 to answer with the stub. It is refused unless
SESSIONS_STATE_DIR points away from tools/sessions/.state, so the owner's real daemon can
never run on the stub by accident (each proof install runs its own isolated instance).
"""

from collections.abc import Mapping
from pathlib import Path

from claude_sessions.config import SettingsError
from claude_sessions.config.paths import DEFAULT_DAEMON_PORT, DEFAULT_STATE_DIR

STUB_ENV = "SIGNAL_SESSIONS_STUB_AGENT"
# Seconds the stub waits before each answer (only read when the stub runs).
STUB_DELAY_ENV = "SIGNAL_SESSIONS_STUB_DELAY_S"
_OFF_VALUES = ("", "0")


class StubRefusedError(SettingsError):
    """The stub agent was asked for on the real state folder."""


def stub_requested(
    environ: Mapping[str, str], state_dir: Path, daemon_port: int | None = None
) -> bool:
    """Whether to use the stub agent.

    Args:
        environ: The environment to read STUB_ENV from.
        state_dir: The daemon's state folder.
        daemon_port: The daemon's port (None: not checked).

    Returns:
        False when STUB_ENV is unset, "" or "0"; True for "1" on a state folder that isn't
        the real one.

    Raises:
        StubRefusedError: STUB_ENV is "1" with the real state folder, or any other value.
    """
    value = environ.get(STUB_ENV, "")
    if value in _OFF_VALUES:
        return False
    if value != "1":
        raise StubRefusedError(f"{STUB_ENV} must be 1 or 0, not {value!r}")
    if state_dir.resolve() == DEFAULT_STATE_DIR.resolve() or daemon_port == DEFAULT_DAEMON_PORT:
        raise StubRefusedError(
            f"{STUB_ENV}=1 is refused on the real state folder or daemon port; set "
            "SESSIONS_STATE_DIR and SESSIONS_DAEMON_PORT to an isolated instance first."
        )
    return True


def stub_delay_s(environ: Mapping[str, str]) -> float:
    """How long the stub waits before each answer; 0 when unset.

    Raises:
        SettingsError: STUB_DELAY_ENV isn't a number of seconds.
    """
    raw = environ.get(STUB_DELAY_ENV, "")
    try:
        delay = float(raw or 0)
    except ValueError as error:
        raise SettingsError(f"{STUB_DELAY_ENV} must be a number, not {raw!r}") from error
    return max(0.0, delay)
