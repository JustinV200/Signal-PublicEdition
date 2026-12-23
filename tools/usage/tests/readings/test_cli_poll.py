"""Tests for the /usage poll, with a fake `claude` (a Python script) so the real one never runs."""

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from usage.guard import GuardSettings, Limits, check_usage, decide
from usage.readings import cli_poll, run_poll
from usage.readings.record import apply_record
from usage.store import read_state
from usage.times import local_now, to_iso

LINES = (
    "Current week (all models): 40% used · day 3 of 7 · resets {d}, 9am (UTC)\n"
    "Current week (Fable): 10% used · resets {d}, 9am (UTC)\n"
)


def _fake(tmp_path, monkeypatch, printed: str, marker: Path | None = None):
    """The `claude_path` that runs this Python script, which prints `printed` (no real call)."""
    script = tmp_path / "fake_claude.py"
    body = f"print({printed!r})\n"
    if marker:
        body += f"open({str(marker)!r}, 'w').close()\n"
    script.write_text(body, encoding="utf-8")
    # The real argv is asserted below; the fake swaps in its script path.
    assert cli_poll.CLAUDE_ARGS == ("-p", "/usage", "--no-session-persistence")
    monkeypatch.setattr(cli_poll, "CLAUDE_ARGS", (str(script),))
    return sys.executable


def _stored_state(tmp_path, now, pct, seen_min_ago):
    seen = to_iso(now - timedelta(minutes=seen_min_ago))
    window = {
        "used_pct": pct,
        "resets_at": to_iso(now + timedelta(hours=2)),
        "changed_at": seen,
        "seen_at": seen,
        "source": "status_line",
    }
    state_file = tmp_path / ".state" / "usage.json"
    state_file.parent.mkdir()
    state_file.write_text(json.dumps({"five_hour": window, "seven_day": None}))
    return state_file


def _printed_lines(now):
    day = now + timedelta(days=2)
    return LINES.format(d=f"{day:%b} {day.day}")


def test_check_refresh_polls_a_stale_reading(tmp_path, monkeypatch):
    now = local_now().replace(microsecond=0)
    claude = _fake(tmp_path, monkeypatch, _printed_lines(now))
    state_file = _stored_state(tmp_path, now, 30, 120)

    result = check_usage(state_file, GuardSettings(claude_path=claude), Limits(), now, refresh=True)

    assert result["code"] == "ok"
    state = read_state(state_file)
    assert state["seven_day"]["used_pct"] == 40.0
    assert state["seven_day"]["source"] == "claude /usage"
    assert result["windows"]["fable_week"]["used_pct"] == 10.0  # reported, not judged
    assert state["cli_error"] is None
    assert not (state_file.parent / "usage-cli.log").exists()  # all lines parsed: no log


def _add_full_week(state_file, now, used_pct):
    """A weekly window from the stream a minute ago, with the reset time the poll will print."""
    day = now + timedelta(days=2)
    resets = datetime(day.year, day.month, day.day, 9, tzinfo=ZoneInfo("UTC"))
    state = read_state(state_file)
    state["seven_day"] = {**state["five_hour"], "used_pct": used_pct, "resets_at": to_iso(resets)}
    state["seven_day"]["source"] = "stream"
    state_file.write_text(json.dumps(state))
    return resets


@pytest.mark.parametrize(
    ("poll_works", "verdict", "code"),
    [(True, "go", "ok"), (False, "pause", "over_limit")],
)
def test_check_refresh_polls_when_over_the_limit(tmp_path, monkeypatch, poll_works, verdict, code):
    now = local_now().replace(microsecond=0)
    marker = tmp_path / "ran"
    printed = _printed_lines(now) if poll_works else "Totally new wording"
    settings = GuardSettings(claude_path=_fake(tmp_path, monkeypatch, printed, marker))
    state_file = _stored_state(tmp_path, now, 30, 1)
    _add_full_week(state_file, now, 100)

    result = check_usage(state_file, settings, Limits(), now, refresh=True)

    assert (result["verdict"], result["code"]) == (verdict, code)
    assert marker.exists()
    # A second check inside poll_minutes doesn't poll again.
    marker.unlink()
    check_usage(state_file, settings, Limits(), now, refresh=True)
    assert not marker.exists()


def test_a_report_landing_during_a_poll_is_kept(tmp_path, monkeypatch):
    now = local_now().replace(microsecond=0)
    claude = _fake(tmp_path, monkeypatch, _printed_lines(now))
    state_file = _stored_state(tmp_path, now, 30, 120)
    resets = _add_full_week(state_file, now, 30)
    real_poll = cli_poll.poll

    def poll_with_a_report(*args):
        answer = real_poll(*args)
        window = {"utilization": 0.95, "resets_at": resets.timestamp()}
        record = {"source": "stream", "windows": {"seven_day": window}}
        apply_record(state_file, record, local_now())
        return answer

    monkeypatch.setattr(cli_poll, "poll", poll_with_a_report)
    settings = GuardSettings(claude_path=claude)

    assert check_usage(state_file, settings, Limits(), now, refresh=True)["code"] == "ok"
    later = now + timedelta(minutes=17)
    assert decide(read_state(state_file), settings, Limits(), later)["code"] == "over_limit"


def test_a_poll_answer_delayed_by_sleep_is_not_trusted_as_new(tmp_path, monkeypatch):
    now = local_now().replace(microsecond=0)
    claude = _fake(tmp_path, monkeypatch, _printed_lines(now))
    state_file = _stored_state(tmp_path, now, 30, 1)
    _add_full_week(state_file, now, 100)

    # Started two hours ago, answering only now.
    run_poll(state_file, claude, now - timedelta(hours=2), None)

    result = decide(read_state(state_file), GuardSettings(), Limits(), now)
    assert result["code"] == "over_limit"


def test_failed_poll_keeps_the_older_reading_and_logs_raw_text(tmp_path, monkeypatch):
    now = local_now().replace(microsecond=0)
    claude = _fake(tmp_path, monkeypatch, "Totally new wording")
    state_file = _stored_state(tmp_path, now, 30, 120)

    assert run_poll(state_file, claude, now, timedelta(minutes=5)) is True
    state = read_state(state_file)
    assert state["five_hour"]["used_pct"] == 30  # untouched
    assert "no known usage line" in state["cli_error"]
    assert state["cli_error_at"]
    assert "Totally new wording" in (state_file.parent / "usage-cli.log").read_text("utf-8")
    # Throttled within the interval; --force (None) runs again; a missing exe is an error too.
    assert run_poll(state_file, claude, now, timedelta(minutes=5)) is False
    assert run_poll(state_file, "no-such-claude-exe", now, None) is True
    assert "claude not found" in read_state(state_file)["cli_error"]
