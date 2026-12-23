"""Tests for reading the guard settings: defaults, and bad values that fall back with a note."""

import pytest

from usage.guard import load_guard_settings


@pytest.mark.parametrize(
    ("toml", "pause", "budget", "fresh", "has_problem"),
    [
        (None, True, 150.0, 30, False),
        ("[guard]\npause_when_unknown = false\ndaily_cost_usd = 20\n", False, 20.0, 30, False),
        ('[guard]\npause_when_unknown = "no"\nfresh_minutes = 1\n', True, 150.0, 30, True),
        ("[guard\n", True, 150.0, 30, True),
    ],
)
def test_load_guard_settings(tmp_path, toml, pause, budget, fresh, has_problem):
    path = tmp_path / "usage.toml"
    if toml is not None:
        path.write_text(toml, encoding="utf-8")
    settings = load_guard_settings(path)
    assert (settings.pause_when_unknown, settings.daily_cost_usd, settings.fresh_minutes) == (
        pause,
        budget,
        fresh,
    )
    assert (settings.settings_problem is not None) is has_problem
