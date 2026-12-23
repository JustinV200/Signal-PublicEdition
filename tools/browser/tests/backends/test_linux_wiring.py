"""The Linux launch path uses the profile preparation and the Wayland flag."""

import sys
from dataclasses import replace

import pytest

from browser_tool.backends import build_launch_options
from browser_tool.backends.local import launch_context
from browser_tool.config import BrowserSettings, Settings
from browser_tool.policy import HostPolicy

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the Linux launch path")


def test_a_headed_wayland_launch_asks_for_wayland(monkeypatch):
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-1")
    # Another channel than msedge, so no browser has to be found.
    options = build_launch_options(BrowserSettings(channel="chrome"), ["--x"])
    assert options["args"][:3] == ["--x", "--no-proxy-server", "--ozone-platform=wayland"]
    assert options["args"][3:] == ["--class=signal-agent-browser"]


@pytest.mark.asyncio
async def test_the_launch_makes_the_profile_owner_only(tmp_path):
    class FakeChromium:
        async def launch_persistent_context(self, *args, **kwargs):
            return "context"

    class FakePlaywright:
        chromium = FakeChromium()

    profile = tmp_path / "profile"
    profile.mkdir(mode=0o755)
    browser = BrowserSettings(channel="chrome", headless=True, profile_dir=str(profile))
    settings = replace(Settings(), browser=browser)

    await launch_context(FakePlaywright(), settings, HostPolicy.from_strings([], []))

    assert profile.stat().st_mode & 0o777 == 0o700
