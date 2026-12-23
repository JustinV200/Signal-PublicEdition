"""The timers file: reading, atomic writing and the effective times."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from trading_desk.config import Cadences
from trading_desk.timers import (
    TimerOverride,
    TimersFileError,
    effective_cadences,
    load_overrides,
    save_override,
)

NOW = datetime(2026, 12, 15, 15, 0, tzinfo=UTC)


def test_missing_file_gives_no_overrides_and_a_round_trip_keeps_set_at(
    tmp_path: Path,
) -> None:
    state = tmp_path / "new-folder"  # save creates it
    assert load_overrides(state).timers == {}
    save_override(state, "premarket", TimerOverride(time="08:45", set_at=NOW))
    saved = save_override(state, "eod", TimerOverride(is_paused=True))
    loaded = load_overrides(state)
    assert loaded == saved and loaded.get("premarket").set_at == NOW
    assert loaded.get("premarket").time == "08:45" and loaded.get("eod").is_paused
    assert loaded.get("research") == TimerOverride()  # a default for a missing id
    assert effective_cadences(Cadences(), loaded).premarket_time == "08:45"
    assert not list(state.glob("*.tmp"))  # the temp file was moved over the real one


@pytest.mark.parametrize(
    "text",
    [
        "{nope",
        "[]",
        json.dumps({"timers": {"lunch": {"paused": False, "time": None}}}),
        json.dumps({"timers": {"eod": {"paused": False, "time": "25:00"}}}),
        json.dumps({"timers": {"eod": {"paused": "yes", "time": None}}}),
        json.dumps({"timers": {"eod": {"paused": False, "time": "1600"}}}),
        json.dumps({"timers": {"eod": {"paused": False, "time": "16:15:30"}}}),
        json.dumps(
            {"timers": {"eod": {"paused": False, "time": None, "set_at": "2026-12-15T10:00"}}}
        ),
    ],
)
def test_a_bad_file_raises_naming_the_file(tmp_path: Path, text: str) -> None:
    (tmp_path / "timers.json").write_text(text, encoding="utf-8")
    with pytest.raises(TimersFileError, match="timers.json can't be read"):
        load_overrides(tmp_path)
    with pytest.raises(TimersFileError):  # and a save refuses to write over it
        save_override(tmp_path, "eod", TimerOverride())
