"""A dialog opened by a daemon with no display gets the desktop's; anything else inherits."""

import sys

import pytest

from signal_confirm.display import child_environment

MANAGER = (sys.executable, "-c", "print('HOME=/other\\nDISPLAY=:1\\nWAYLAND_DISPLAY=wayland-1')")


def test_a_daemon_without_a_display_gets_only_the_desktops_display():
    assert child_environment({"HOME": "/me"}, MANAGER, "linux") == {
        "HOME": "/me",
        "DISPLAY": ":1",
        "WAYLAND_DISPLAY": "wayland-1",
    }


@pytest.mark.parametrize(
    ("environ", "command", "platform"),
    [
        ({"DISPLAY": ":0"}, MANAGER, "linux"),
        ({}, MANAGER, "win32"),
        ({}, (sys.executable, "-c", "print('HOME=/me')"), "linux"),
        ({}, ("/no/such/systemctl",), "linux"),
    ],
    ids=["has-one", "windows", "no-desktop-yet", "no-systemd"],
)
def test_otherwise_the_child_inherits(environ, command, platform):
    assert child_environment(environ, command, platform) is None
