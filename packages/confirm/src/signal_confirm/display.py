"""The environment a dialog child starts with: the caller's, plus the desktop's display on Linux.

A daemon that systemd starts at boot, before anyone logs in, has no DISPLAY, so its dialogs
could never open. The desktop gives its display to the user's systemd when it starts, so it is
read from there each time a dialog opens. Everywhere else the child just inherits.
"""

import logging
import os
import subprocess
import sys
from collections.abc import Mapping, Sequence

DISPLAY_KEYS = ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY")
SHOW_ENVIRONMENT = ("systemctl", "--user", "show-environment")
SYSTEMCTL_TIMEOUT_S = 5.0

logger = logging.getLogger(__name__)


def child_environment(
    environ: Mapping[str, str] = os.environ,
    command: Sequence[str] = SHOW_ENVIRONMENT,
    platform: str = sys.platform,
) -> dict[str, str] | None:
    """The dialog child's environment, or None to inherit the caller's unchanged.

    Args:
        environ: The caller's environment.
        command: Prints the user manager's variables, one KEY=value a line.
        platform: Which platform's rules apply (sys.platform).

    Returns:
        None off Linux, when a display is already set, and when systemd knows of none.
    """
    # Tk needs DISPLAY; a Wayland desktop gives one too, through XWayland.
    if platform != "linux" or environ.get("DISPLAY"):
        return None
    try:
        shown = subprocess.run(
            command, capture_output=True, timeout=SYSTEMCTL_TIMEOUT_S, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        logger.warning("Couldn't ask systemd for the desktop's display", exc_info=True)
        return None
    pairs = (line.partition("=") for line in shown.stdout.decode(errors="replace").splitlines())
    found = {key: value for key, _, value in pairs if key in DISPLAY_KEYS and value}
    return {**environ, **found} if found else None
