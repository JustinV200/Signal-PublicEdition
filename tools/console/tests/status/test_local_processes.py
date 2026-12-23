"""scan_processes: which browser process on the Signal profile counts, per platform."""

from pathlib import Path

import pytest

from signal_console.status import local_processes

PROFILE = Path("/repo/tools/browser/.profile")


class _Process:
    def __init__(self, name, args):
        self.info = {"name": name}
        self._args = args

    def cmdline(self):
        return self._args


@pytest.mark.parametrize(
    ("platform", "name", "profile_arg", "is_running"),
    [
        ("linux", "chromium", str(PROFILE), True),
        ("linux", "brave", str(PROFILE), True),
        ("linux", "chrome", "/home/me/.config/chromium", False),  # someone's own browser
        ("linux", "firefox", str(PROFILE), False),
        ("win32", "msedge.exe", str(PROFILE), True),
        ("win32", "chrome", str(PROFILE), False),
    ],
)
def test_a_browser_counts_only_on_the_signal_profile(
    monkeypatch, platform, name, profile_arg, is_running
):
    process = _Process(name, [name, f"--user-data-dir={profile_arg}"])
    monkeypatch.setattr(local_processes.sys, "platform", platform)
    monkeypatch.setattr(local_processes.psutil, "process_iter", lambda attrs: [process])

    assert local_processes.scan_processes(PROFILE).is_desktop_browser_running is is_running
