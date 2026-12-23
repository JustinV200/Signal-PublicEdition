"""Background setup calls run at low priority; foreground ones are left alone."""

import pytest

from signal_console.setup_cli import low_priority
from signal_console.setup_cli.priority import BELOW_NORMAL

ARGV = ["uv", "run", "setup"]


@pytest.mark.parametrize(
    ("platform", "is_background", "argv", "extra"),
    [
        ("win32", True, ARGV, {"creationflags": BELOW_NORMAL}),
        ("linux", True, ["/bin/nice", "-n", "10", *ARGV], {}),
        ("win32", False, ARGV, {}),
        ("linux", False, ARGV, {}),
    ],
)
def test_background_calls_run_below_normal(monkeypatch, platform, is_background, argv, extra):
    monkeypatch.setattr("shutil.which", lambda name: "/bin/nice")

    assert low_priority(list(ARGV), is_background, platform) == (argv, extra)
