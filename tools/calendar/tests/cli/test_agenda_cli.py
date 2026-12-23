"""Tests for `calendar agenda --from`: the read starts at that day's local midnight."""

import json
from datetime import datetime, timedelta

import pytest
from support.fakes import FakeSession

from calendar_tool.cli import commands, main
from calendar_tool.google_api import CalendarClient


def test_from_reads_whole_days_that_have_passed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    event = {"id": "e1", "summary": "Gym", "start": {"date": "2026-10-02"}}
    session = FakeSession(
        {
            "users/me/calendarList": {"items": [{"id": "a", "selected": True}]},
            "calendars/a/events": {"items": [event]},
        }
    )
    monkeypatch.setattr(commands, "build_client", lambda: CalendarClient(session))

    assert main(["agenda", "--json", "--from", "2026-10-01", "--days", "3"]) == 0

    params = session.calls[-1].params
    start = datetime(2026, 10, 1).astimezone()
    assert params["timeMin"] == start.isoformat()
    assert params["timeMax"] == (start + timedelta(days=3)).isoformat()
    assert json.loads(capsys.readouterr().out)["events"][0]["id"] == "e1"
