"""sessions.toml: the auto-close hours, their default and what is refused."""

from pathlib import Path

import pytest

from claude_sessions.config import SettingsError, load_auto_close_hours


def _hours(tmp_path: Path, toml: str | None) -> float:
    file = tmp_path / "sessions.toml"
    if toml is not None:
        file.write_text(toml, encoding="utf-8")
    return load_auto_close_hours(file)


@pytest.mark.parametrize(
    ("toml", "expected"),
    [
        (None, 2.0),
        ("[auto_close]\ninactive_hours = 0\n", 0.0),
        ("[auto_close]\ninactive_hours = 1.5\n", 1.5),
        ("[other]\nx = 1\n", 2.0),
    ],
    ids=["missing_file", "zero_turns_off", "float", "missing_key"],
)
def test_auto_close_hours_are_read(tmp_path: Path, toml: str | None, expected: float) -> None:
    assert _hours(tmp_path, toml) == expected


@pytest.mark.parametrize(
    "toml",
    ['[auto_close]\ninactive_hours = "x"', "[auto_close]\ninactive_hours = 200",
     "[auto_close]\ninactive_hours = true", "[auto_close\n", "auto_close = 2\n"],
    ids=["string", "too_big", "bool", "bad_toml", "not_a_table"],
)  # fmt: skip
def test_bad_auto_close_hours_are_refused(tmp_path: Path, toml: str) -> None:
    with pytest.raises(SettingsError):
        _hours(tmp_path, toml)
