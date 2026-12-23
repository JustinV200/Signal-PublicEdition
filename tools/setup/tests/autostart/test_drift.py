"""`outside_words`: a task whose live time differs from its tool's settings file says so.

Fakes only: small .psd1 files written into tmp_path, a stubbed OS, no Task Scheduler.
"""

import pytest

from signal_setup import platforms
from signal_setup.autostart.drift import outside_words
from signal_setup.registry import autostarts

DIGEST = (
    "mail-digest",
    "tools/mail-digest/schedule.psd1",
    "@{\n    RunTimes = @('07:00','19:00')\n}\n",
)
CALENDAR = (
    "calendar",
    "tools/calendar/schedule/schedule.psd1",
    "@{\n    IntervalMinutes = 10\n}\n",
)
WIN, LINUX = platforms.WINDOWS, platforms.LINUX


def daily(*times: str) -> dict:
    return {"kind": "daily", "times": list(times)}


@pytest.mark.parametrize(
    ("tool", "file", "live", "os_name", "expect"),
    [
        ("mail-digest", DIGEST, daily("19:00", "07:00"), WIN, None),  # same set, other order
        ("mail-digest", DIGEST, daily("07:30", "19:00"), WIN, "at 07:30, 19:00; Signal's settings"),
        ("calendar", CALENDAR, {"kind": "interval", "minutes": 45}, WIN, "every 45 minutes"),
        ("calendar", CALENDAR, {"kind": "interval", "minutes": 10}, WIN, None),
        ("mail-digest", None, daily("07:30"), WIN, None),  # no settings file, no claim
        ("mail-digest", DIGEST, {"kind": "logon"}, WIN, None),
        ("mail-digest", DIGEST, daily("07:30"), LINUX, None),  # Linux edits only the live unit
        (None, None, daily("07:30"), WIN, None),  # an entry with no when_setting
    ],
)
def test_outside_words(tmp_path, monkeypatch, tool, file, live, os_name, expect):
    monkeypatch.setattr(platforms, "current", lambda: os_name)
    if file:
        path = tmp_path / file[1]
        path.parent.mkdir(parents=True)
        path.write_text(file[2], encoding="utf-8")
    entry = next(e for e in autostarts() if (e.tool == tool if tool else not e.when_setting))
    words = outside_words(tmp_path, entry, live)
    assert (words is None) if expect is None else (expect in words)
