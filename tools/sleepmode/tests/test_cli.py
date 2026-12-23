"""Tests for the `sleepmode status` command: words by default, JSON with --json."""

import json
from datetime import datetime

import pytest

from sleepmode import cli
from sleepmode.control import SleepState, SleepStatus, describe_status
from sleepmode.screens import DDC_OFF, MonitorResult

DISPLAY5 = "DISPLAY5"

ASLEEP = SleepStatus(
    SleepState(
        is_asleep=True,
        session_id="s1",
        since=datetime(2026, 12, 15, 23, 0),
        monitors=(MonitorResult(DISPLAY5, "MAIN-27", DDC_OFF, "read back: off", (0, 0, 1, 1)),),
        lighting=("OpenRGB turned off 5 of 6 devices",),
        notes=("OpenRGB couldn't turn off desk lamp",),
    ),
    is_keeper_running=True,
)


class _FakeSleepMode:
    def status(self) -> SleepStatus:
        return ASLEEP


@pytest.mark.parametrize("as_json", [True, False])
def test_status_prints_json_with_the_flag_and_todays_words_without(
    monkeypatch, capsys, as_json
) -> None:
    monkeypatch.setattr(cli, "build_sleep_mode", _FakeSleepMode)
    monkeypatch.setattr(cli, "_configure_logging", lambda: None)

    with pytest.raises(SystemExit) as exited:
        cli.main(["status", "--json"] if as_json else ["status"])

    out = capsys.readouterr().out
    assert exited.value.code == 0
    if as_json:
        assert json.loads(out) == {
            "asleep": True,
            "since": "2026-12-15T23:00:00",
            "wake_at": None,
            "woke_at": None,
            "woke_by": None,
            "keeper_running": True,
            "monitors": [
                {
                    "device_name": DISPLAY5,
                    "friendly_name": "MAIN-27",
                    "method": DDC_OFF,
                    "detail": "read back: off",
                    "is_projector": False,
                }
            ],
            "lighting": ["OpenRGB turned off 5 of 6 devices"],
            "notes": ["OpenRGB couldn't turn off desk lamp"],
        }
    else:
        assert out == describe_status(ASLEEP) + "\n"
