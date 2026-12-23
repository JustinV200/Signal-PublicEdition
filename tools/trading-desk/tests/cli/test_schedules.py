"""`trading-desk schedules`: the contract v2 shape, next times, the actions and their refusals."""

import dataclasses
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from trading_desk.cli import main, schedule_edit, schedules
from trading_desk.config import Settings
from trading_desk.timers import Overrides, TimerOverride, load_overrides

V1_KEYS = {
    "id", "name", "next_run", "last_run", "last_result", "last_detail",
    "paused", "can_pause", "can_run_now",
}  # fmt: skip
V2_KEYS = V1_KEYS | {"words", "can_remove", "can_edit", "when", "options", "why_not"}
# A Tuesday, 10:00 New York time (15:00 UTC in December): pre-market is past.
NOW = datetime(2026, 12, 15, 15, 0, tzinfo=UTC)


@pytest.fixture
def configured(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> Settings:
    """The desk's config and daemon probe faked for every command (never the real files)."""
    monkeypatch.setattr(schedules, "load_settings", lambda _path: settings)
    monkeypatch.setattr(schedule_edit, "load_settings", lambda _path: settings)
    monkeypatch.setattr(schedules, "is_daemon_up", lambda: True)
    return settings


def _list(capsys: pytest.CaptureFixture) -> dict[str, dict]:
    """Run `schedules` and return its rows by id."""
    assert main(["schedules", "--json"]) == 0
    return {row["id"]: row for row in json.loads(capsys.readouterr().out)["schedules"]}


@pytest.mark.parametrize(
    ("research", "ids"), [(True, ["premarket", "eod", "research"]), (False, ["premarket", "eod"])]
)
def test_rows_follow_the_contract_v2(settings: Settings, research: bool, ids: list[str]) -> None:
    settings = dataclasses.replace(
        settings, research=dataclasses.replace(settings.research, enabled=research)
    )
    answer = schedules.schedules_json(settings, NOW)
    assert answer["version"] == 2
    rows = answer["schedules"]
    assert [row["id"] for row in rows] == ids
    assert all(set(row) == V2_KEYS and row["can_pause"] and row["can_edit"] for row in rows)
    assert not any(row["can_remove"] or row["can_run_now"] for row in rows)
    # EOD 16:15 today; pre-market 09:00 and research 08:30 are tomorrow (all New York time).
    by_id = {row["id"]: row for row in rows}
    assert by_id["eod"]["next_run"] == "2026-12-15T21:15:00+00:00"
    assert by_id["premarket"]["next_run"] == "2026-12-16T14:00:00+00:00"
    assert by_id["eod"]["words"] == "Trading days at 4:15 PM New York time"
    assert by_id["eod"]["when"] == {
        "kind": "time_of_day",
        "value": "16:15",
        "tz": "America/New_York",
    }
    assert by_id["eod"]["why_not"]["remove"] == schedule_edit.REMOVE_REFUSED
    # With the daemon off nothing fires, so there's no next time.
    off = schedules.schedules_json(settings, NOW, daemon_up=False)["schedules"]
    assert all(row["next_run"] is None for row in off)
    # An override moves the time and the next run.
    moved = Overrides({"premarket": TimerOverride(time="08:45")})
    row = schedules.schedules_json(settings, NOW, overrides=moved)["schedules"][0]
    assert row["when"]["value"] == "08:45" and row["next_run"] == "2026-12-16T13:45:00+00:00"


@pytest.mark.parametrize(
    ("argv", "code", "words"),
    [
        (["remove", "eod"], 1, schedule_edit.REMOVE_REFUSED),
        (["run", "eod"], 1, schedule_edit.RUN_REFUSED),
        (["pause", "bogus"], 1, "the schedules are premarket, eod, research"),
        (["set", "eod", "--when", "25:00"], 1, "--when must be HH:MM (New York time)"),
        (["set", "eod"], 2, "needs --when"),
        (["pause"], 2, "needs a schedule id"),
    ],
)
def test_refusals_say_why_and_print_nothing(
    configured: Settings, capsys: pytest.CaptureFixture, argv: list[str], code: int, words: str
) -> None:
    if code == 2:  # a usage error: argparse exits
        with pytest.raises(SystemExit) as exit_info:
            main(["schedules", *argv])
        assert exit_info.value.code == 2
    else:
        assert main(["schedules", *argv]) == code
    captured = capsys.readouterr()
    assert words in captured.err and captured.out == ""


def test_pause_and_set_round_trip(
    configured: Settings, capsys: pytest.CaptureFixture, timers_dir: Path
) -> None:
    assert main(["schedules", "pause", "research"]) == 0
    capsys.readouterr()
    row = _list(capsys)["research"]
    assert row["paused"] is True and row["next_run"] is None
    assert main(["schedules", "resume", "research"]) == 0
    capsys.readouterr()
    assert _list(capsys)["research"]["paused"] is False

    assert main(["schedules", "set", "premarket", "--when", "08:45"]) == 0
    capsys.readouterr()
    assert _list(capsys)["premarket"]["when"]["value"] == "08:45"

    # Before research (08:30) breaks the order: refused in words, the file unchanged.
    before = (timers_dir / "timers.json").read_text(encoding="utf-8")
    assert main(["schedules", "set", "premarket", "--when", "08:00"]) == 1
    assert "after the research run (08:30)" in capsys.readouterr().err
    assert (timers_dir / "timers.json").read_text(encoding="utf-8") == before
    assert load_overrides(timers_dir).get("premarket").time == "08:45"


def test_fails_on_a_bad_config_or_timers_file(
    configured: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
    timers_dir: Path,
) -> None:
    timers_dir.mkdir()
    (timers_dir / "timers.json").write_text("{nope", encoding="utf-8")
    assert main(["schedules"]) == 1
    assert "timers.json can't be read" in capsys.readouterr().err

    (timers_dir / "timers.json").unlink()

    def broken(_path: object) -> Settings:
        raise schedules.ConfigError("no books")

    monkeypatch.setattr(schedules, "load_settings", broken)
    assert main(["schedules"]) == 1
    assert "no books" in capsys.readouterr().err
