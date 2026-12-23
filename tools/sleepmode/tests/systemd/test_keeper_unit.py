"""Tests for starting the keeper as a systemd unit, against a fake systemd."""

import subprocess

import pytest

from sleepmode.keeper import KeeperOptions
from sleepmode.systemd import start_keeper_unit

OPTIONS = KeeperOptions("abc123def456789", rects=(), keep_display_on=True, grace_s=5.0)


@pytest.mark.parametrize("state", ["active", "inactive"])
def test_the_unit_is_inhibited_wakes_when_it_ends_and_a_dead_start_stops_it(state: str) -> None:
    calls: list[list[str]] = []

    def run(args: list[str]) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        out = f"ActiveState={state}\nMainPID=77\n" if "show" in args else ""
        return subprocess.CompletedProcess(args, 0, out, "")

    def start():
        return start_keeper_unit(OPTIONS, 0, run=run, python="/py", started_at=lambda pid: 5)

    if state == "active":
        assert (start().pid, start().created) == (77, 5)
    else:
        with pytest.raises(OSError):
            start()
        assert calls[-1][2:] == [
            "stop",
            "--no-block",
            "signal-sleepmode-keeper-abc123def456.service",
        ]
    created = calls[0]
    assert created[created.index("--") + 1] == "systemd-inhibit"
    assert "--what=sleep" in created  # never `idle`: the screen must still lock
    assert (
        '--property=ExecStopPost="/py" -m sleepmode wake --reason keeper-died '
        "--session abc123def456789"
    ) in created
