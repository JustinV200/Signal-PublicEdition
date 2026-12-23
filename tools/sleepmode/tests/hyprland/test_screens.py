"""Tests for HyprScreens with a fake hyprctl: what counts as off, and that wake enables all."""

import pytest
from support.fakes import MAIN

from sleepmode.hyprland import HyprlandError, screens
from sleepmode.screens import BLACK_WINDOW, DPMS_OFF


@pytest.mark.parametrize(
    ("is_on_after", "eval_error", "method"),
    [(False, False, DPMS_OFF), (True, False, BLACK_WINDOW), (False, True, BLACK_WINDOW)],
    ids=["off confirmed", "still on", "eval refused"],
)
def test_only_a_confirmed_dpms_off_counts(monkeypatch, is_on_after, eval_error, method) -> None:
    def refuse(code: str) -> None:
        if eval_error:
            raise HyprlandError("lua error")

    monkeypatch.setattr(screens, "eval_lua", refuse)
    monkeypatch.setattr(screens, "outputs_on", lambda: {MAIN.device_name: is_on_after})
    [result] = screens.HyprScreens(sleep=lambda s: None).power_off([MAIN])
    assert result.method == method


def test_power_on_with_no_list_enables_every_output_and_stops_the_guard(monkeypatch) -> None:
    ran: list[str] = []
    monkeypatch.setattr(screens, "eval_lua", ran.append)
    assert screens.HyprScreens().power_on([]) == {}
    assert "SIGNAL_SLEEP.stop()" in ran[0] and 'action = "enable"' in ran[0]
    assert "monitor =" not in ran[0]
