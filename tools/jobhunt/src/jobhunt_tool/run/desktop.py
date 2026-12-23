"""Waits for the desktop a run's browser needs (the timer also fires with nobody logged in)."""

import os
from collections.abc import Callable, Mapping
from pathlib import Path

from jobhunt_tool.schedule import Runner

DISPLAY_KEYS = ("WAYLAND_DISPLAY", "DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE")
POLL_S = 30
LIMIT_S = 3 * 60 * 60
_SYSTEMCTL_TIMEOUT_S = 30.0


def wait_for_desktop(
    run: Runner,
    sleep: Callable[[float], None],
    limit_s: int = LIMIT_S,
    environ: Mapping[str, str] = os.environ,
) -> dict[str, str] | None:
    """The desktop's display variables once its Wayland socket exists, or None after `limit_s`."""
    waited = 0
    while True:
        found = _display_env(run)
        if _has_socket(found, environ):
            return found
        if waited >= limit_s:
            return None
        sleep(POLL_S)
        waited += POLL_S


def _display_env(run: Runner) -> dict[str, str]:
    """The display variables the logged-in desktop gave the user manager."""
    code, out, _ = run(["systemctl", "--user", "show-environment"], _SYSTEMCTL_TIMEOUT_S)
    if code != 0:
        return {}
    pairs = (line.partition("=") for line in out.splitlines())
    return {key: value for key, _, value in pairs if key in DISPLAY_KEYS}


def _has_socket(found: dict[str, str], environ: Mapping[str, str]) -> bool:
    name = found.get("WAYLAND_DISPLAY")
    if not name:
        return False
    runtime = environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return (Path(runtime) / name).is_socket()
