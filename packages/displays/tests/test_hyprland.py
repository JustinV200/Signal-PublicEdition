"""Tests for the Hyprland monitor listing (a fake subprocess.run, no desktop needed)."""

import json
import subprocess

import pytest

from signal_displays import pick_projector
from signal_displays.hyprland import list_hyprland_monitors


def output(name: str, x: int, **extra: object) -> dict:
    base = {
        "name": name,
        "make": "",
        "model": "",
        "description": f"{name} panel",
        "width": 1920,
        "height": 1080,
        "scale": 1.0,
        "x": x,
        "y": 0,
        "transform": 0,
    }
    return base | extra


def fake_run(monkeypatch: pytest.MonkeyPatch, result: object) -> None:
    def run(argv: list[str], **_kwargs: object) -> subprocess.CompletedProcess:
        assert argv[:3] == ["hyprctl", "--instance", "0"]
        if isinstance(result, BaseException):
            raise result
        return subprocess.CompletedProcess(argv, result[0], result[1], "")

    monkeypatch.setattr(subprocess, "run", run)


def test_monitor_list_maps_to_monitors(monkeypatch: pytest.MonkeyPatch) -> None:
    named_workspace = {"name": "board"}  # a named workspace has no id
    reply = [
        output("HDMI-A-1", 2560, make="PROJ-1", model="TV", scale=1.5),
        output("DP-1", 0, transform=1, activeWorkspace=named_workspace),
    ]
    fake_run(monkeypatch, (0, json.dumps(reply)))
    projector, rotated = list_hyprland_monitors()
    assert pick_projector([projector, rotated], "proj-1") is projector
    assert (projector.device_name, projector.logical_size) == ("HDMI-A-1", (1280, 720))
    assert (rotated.width, rotated.height) == (1080, 1920)
    assert rotated.is_primary and not projector.is_primary
    assert rotated.friendly_name == "DP-1 panel"


@pytest.mark.parametrize(
    "result",
    [FileNotFoundError(), (1, "no such instance"), (0, "not json"), (0, '[{"name": "x"}]')],
)
def test_failures_are_oserror(monkeypatch: pytest.MonkeyPatch, result: object) -> None:
    fake_run(monkeypatch, result)
    with pytest.raises(OSError):
        list_hyprland_monitors()
