"""Tests for the check made before every key: when it lets typing go on, and when not."""

import json
import subprocess
from types import SimpleNamespace

import pytest

from keyforge.replay import TypingUnavailable, hyprland

_WINDOW = {"address": "0x1", "xwayland": False, "title": "target"}


def _layers(level: str, namespace: str) -> dict:
    """`hyprctl layers` with one surface at `level` on a second monitor."""
    levels = {"0": [], "1": [], "2": [], "3": []}
    other = {**levels, level: [{"namespace": namespace}]}
    return {"DP-1": {"levels": levels}, "DP-2": {"levels": other}}


@pytest.mark.parametrize(
    ("locked", "layers", "refusal"),
    [
        ({"locked": False}, _layers("2", "waybar"), None),
        # Below the windows nothing covers them.
        ({"locked": False}, _layers("1", "wallpaper"), None),
        ({"locked": False}, _layers("2", "launcher"), "'launcher' is open"),
        ({"locked": False}, _layers("3", "something-new"), "passive_layers"),
        ({"locked": True}, _layers("2", "waybar"), "locked"),
        ({"locked": False}, {"DP-1": {}}, "as expected"),
        # hyprctl itself failing.
        (None, None, "couldn't ask Hyprland"),
    ],
)
def test_the_check_before_a_key(
    monkeypatch: pytest.MonkeyPatch, locked: dict, layers: dict, refusal: str | None
) -> None:
    def run(argv: list[str], **_options):
        assert argv == ["hyprctl", "--batch", "j/activewindow ; j/locked ; j/layers"]
        if locked is None:
            raise subprocess.CalledProcessError(1, argv)
        replies = (_WINDOW, locked, layers)
        return SimpleNamespace(stdout="\n\n\n".join(json.dumps(r) for r in replies))

    fake = SimpleNamespace(run=run, SubprocessError=subprocess.SubprocessError)
    monkeypatch.setattr(hyprland, "subprocess", fake)

    if refusal is None:
        assert hyprland.active_window(("waybar",)).address == "0x1"
        return
    with pytest.raises(TypingUnavailable, match=refusal):
        hyprland.active_window(("waybar",))
