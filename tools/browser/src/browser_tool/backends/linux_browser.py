"""Which browser the local backend launches on Linux, and the launch options it needs.

Windows drives the installed Edge by Playwright channel and never comes here
(local.build_launch_options).
"""

import os
import shutil
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from browser_tool.backends.types import BackendError
from browser_tool.config import BrowserSettings

# Chromium first: it's in Arch's own repo, and installing Edge later won't switch
# the profile's browser.
LINUX_BROWSERS = (
    "chromium",
    "chromium-browser",
    "google-chrome-stable",
    "google-chrome",
    "microsoft-edge-stable",
    "microsoft-edge",
    "brave",
    "brave-browser",
)
# The default channel, and the one in every copied config: here it means "any of the above".
ANY_BROWSER_CHANNEL = "msedge"
WAYLAND_ARG = "--ozone-platform=wayland"
# Window classes, stable: people write their own window rules against them.
# `signal-agent...` is a window nobody has to look at.
# The jobs and checker ones are keyed by profile folder.
AGENT_CLASS = "signal-agent-browser"
CLASS_BY_PROFILE = {
    ".profile-jobs": "signal-agent-jobs",
    ".profile-checker": "signal-agent-checker",
}
NO_BROWSER = "no Chromium-family browser is installed (Arch: sudo pacman -S chromium)"
NO_DESKTOP = "there is no desktop session here, so the browser can't open its window"


def linux_launch_options(
    browser: BrowserSettings,
    environ: Mapping[str, str] = os.environ,
    which: Callable[[str], str | None] = shutil.which,
) -> dict[str, Any]:
    """The launch options that take the place of Windows' `channel`.

    Args:
        browser: Browser settings (channel, headless, profile_dir).
        environ: Where WAYLAND_DISPLAY and DISPLAY are looked for.
        which: Finds a program on PATH; tests pass a fake.

    Returns:
        "executable_path" (the default channel) or "channel" (any other), and
        "args", the flags to append.

    Raises:
        BackendError: No browser is installed, or a window is wanted with no desktop session.
    """
    options: dict[str, Any] = {"channel": browser.channel}
    if browser.channel == ANY_BROWSER_CHANNEL:
        path = next((found for name in LINUX_BROWSERS if (found := which(name))), None)
        if path is None:
            raise BackendError(NO_BROWSER)
        options = {"executable_path": path}
    is_wayland = bool(environ.get("WAYLAND_DISPLAY"))
    if not browser.headless and not is_wayland and not environ.get("DISPLAY"):
        raise BackendError(NO_DESKTOP)
    args = []
    if not browser.headless:
        if is_wayland:
            args.append(WAYLAND_ARG)
        window_class = CLASS_BY_PROFILE.get(Path(browser.profile_dir).name, AGENT_CLASS)
        args.append(f"--class={window_class}")
    options["args"] = args
    return options
