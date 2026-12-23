"""Which browser and flags a Linux launch gets."""

import pytest

from browser_tool.backends import BackendError
from browser_tool.backends.linux_browser import linux_launch_options
from browser_tool.config import BrowserSettings

WAYLAND = {"WAYLAND_DISPLAY": "wayland-1", "DISPLAY": ":0"}
X_ONLY = {"DISPLAY": ":0"}
HEADED = BrowserSettings()
HEADLESS = BrowserSettings(headless=True)
EDGE_AND_CHROMIUM = ("microsoft-edge", "chromium")
CHROMIUM = {"executable_path": "/usr/bin/chromium", "args": []}
AGENT = "--class=signal-agent-browser"
SHOWN = {**CHROMIUM, "args": [AGENT]}
ON_WAYLAND = ["--ozone-platform=wayland"]


@pytest.mark.parametrize(
    ("browser", "environ", "installed", "expected"),
    [
        (HEADED, X_ONLY, EDGE_AND_CHROMIUM, SHOWN),
        (HEADED, X_ONLY, (), "pacman -S chromium"),
        (BrowserSettings(channel="chrome"), X_ONLY, (), {"channel": "chrome", "args": [AGENT]}),
        (HEADED, {}, ("chromium",), "no desktop session"),
        (HEADED, WAYLAND, ("chromium",), {**CHROMIUM, "args": [*ON_WAYLAND, AGENT]}),
        (HEADLESS, WAYLAND, ("chromium",), CHROMIUM),
        (HEADLESS, {}, ("chromium",), CHROMIUM),
    ],
    ids=["order", "none", "other-channel", "no-display", "wayland", "headless", "headless-bare"],
)
def test_linux_launch_options(browser, environ, installed, expected):
    def which(name):
        return f"/usr/bin/{name}" if name in installed else None

    if isinstance(expected, str):
        with pytest.raises(BackendError, match=expected):
            linux_launch_options(browser, environ, which)
        return
    assert linux_launch_options(browser, environ, which) == expected


@pytest.mark.parametrize(
    ("profile_dir", "window_class"),
    [
        (".profile", "signal-agent-browser"),
        (".profile-jobs", "signal-agent-jobs"),
        ("/srv/signal/.profile-jobs", "signal-agent-jobs"),
        (".profile-checker", "signal-agent-checker"),
    ],
)
def test_the_window_class_follows_the_profile(profile_dir, window_class):
    browser = BrowserSettings(channel="chrome", profile_dir=profile_dir)
    options = linux_launch_options(browser, X_ONLY)
    assert options["args"] == [f"--class={window_class}"]
