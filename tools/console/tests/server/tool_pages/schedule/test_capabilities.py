"""What each kind of row can do and why not: tool rows (untrusted), setup rows and waits."""

import pytest

from signal_console.server.tool_pages.schedule._rows.capabilities import (
    contract_caps,
    setup_caps,
    wait_caps,
)

TIME = {"kind": "time_of_day", "value": "09:00", "tz": "America/New_York"}
V2 = {"version": 2, "can_pause": True, "can_run_now": True}


@pytest.mark.parametrize(
    ("schedule", "expected"),
    [
        (  # trading-desk: pause on, remove off with its words, a time of day
            {**V2, "why_not": {"remove": "built into the desk"}, "when": TIME, "can_edit": True},
            {
                "can_pause": True,
                "can_remove": False,
                "can_edit": True,
                "when": TIME,
                "why_not": {
                    "pause": None,
                    "run": None,
                    "remove": "built into the desk",
                    "edit": None,
                },
            },
        ),
        (  # sleepmode wake: a datetime
            {
                **V2,
                "can_pause": False,
                "when": {"kind": "datetime", "value": "2026-12-16T07:00", "tz": None},
            },
            {"when": {"kind": "datetime", "value": "2026-12-16T07:00", "tz": None}},
        ),
        (  # v1: only pause and run, the rest "doesn't offer this yet"
            {"can_pause": False, "can_run_now": True, "can_remove": True},
            {
                "can_remove": False,
                "can_edit": False,
                "why_not": {
                    "pause": "Tool doesn't offer this yet",
                    "run": None,
                    "remove": "Tool doesn't offer this yet",
                    "edit": "Tool doesn't offer this yet",
                },
            },
        ),
        (  # a false v2 flag with no words gets the stock words
            {**V2, "can_pause": False},
            {
                "why_not": {
                    "pause": "Tool doesn't offer this",
                    "run": None,
                    "remove": "Tool doesn't offer this",
                    "edit": "Tool doesn't offer this",
                }
            },
        ),
        (  # hostile: long value, a flag-like option name, a non-boolean flag, long words
            {
                **V2,
                "can_remove": "yes",
                "when": {"kind": "time_of_day", "value": "9" * 500, "tz": None},
                "why_not": {"remove": "x" * 900},
                "options": [
                    {"name": "--x", "label": "x", "type": "bool", "value": True},
                    {"name": "timeout", "label": "Timeout", "type": "int", "value": 5, "min": 1},
                    {"name": "mode", "label": "M", "type": "choice", "value": "a", "choices": [1]},
                ],
            },
            {
                "can_remove": False,
                "when": None,
                "options": [
                    {"name": "timeout", "label": "Timeout", "type": "int", "value": 5, "min": 1}
                ],
            },
        ),
    ],
    ids=["desk", "wake", "v1", "stock-words", "hostile"],
)
def test_contract_caps(schedule, expected):
    caps = contract_caps(schedule, "Tool")

    assert {key: caps[key] for key in expected} == expected
    assert all(len(words or "") <= 300 for words in caps["why_not"].values())


CANT_CHANGE = "its trigger is one this page can't change; change it in "
DAILY = {"kind": "daily", "times": ["07:00"]}


@pytest.mark.parametrize(
    ("task", "platform", "expected"),
    [
        (
            {"state": "on", "when": DAILY, "impact": "mail stops"},
            "windows",
            {
                "can_pause": True,
                "can_remove": True,
                "can_edit": True,
                "remove_impact": "mail stops",
            },
        ),
        (
            {"state": "on", "when": {"kind": "interval", "minutes": 10}},
            "windows",
            {"can_edit": True, "when": {"kind": "interval", "minutes": 10}},
        ),
        (
            {"state": "on", "when": {"kind": "logon"}, "impact": "the desk stops"},
            "windows",
            {
                "can_edit": False,
                "can_remove": True,
                "remove_impact": "the desk stops",
                "why_not": {
                    "pause": None,
                    "run": None,
                    "remove": None,
                    "edit": "it starts at login, so there's no time to change",
                },
            },
        ),
        (
            {"state": "on", "when": {"kind": "logon"}, "protected": "the console needs it"},
            "windows",
            {
                "is_protected": True,
                "can_pause": False,
                "can_remove": False,
                "remove_impact": None,
                "why_not": {
                    "pause": "the console needs it",
                    "run": None,
                    "remove": "the console needs it",
                    "edit": "it starts at login, so there's no time to change",
                },
            },
        ),
        (
            {"state": "missing", "when": DAILY},
            "windows",
            {
                "can_restore": True,
                "can_pause": False,
                "can_remove": False,
                "can_edit": False,
                "why_not": {
                    "pause": "it isn't set up; Set up again adds it back",
                    "run": None,
                    "remove": "it isn't set up; Set up again adds it back",
                    "edit": "it isn't set up; Set up again adds it back",
                },
            },
        ),
        (
            {"state": "on", "when": {"kind": "other"}},
            "windows",
            {
                "can_edit": False,
                "why_not": {
                    "pause": None,
                    "run": None,
                    "remove": None,
                    "edit": f"{CANT_CHANGE}Task Scheduler",
                },
            },
        ),
        (
            {"state": "on", "when": None},
            "linux",
            {
                "can_edit": False,
                "why_not": {
                    "pause": None,
                    "run": None,
                    "remove": None,
                    "edit": f"{CANT_CHANGE}its systemd timer",
                },
            },
        ),
    ],
    ids=["daily", "interval", "logon", "protected", "missing", "other", "linux-other"],
)
def test_setup_caps(task, platform, expected):
    caps = setup_caps(task, platform)

    assert {key: caps[key] for key in expected} == expected


@pytest.mark.parametrize(
    ("kwargs", "can_edit", "edit_words"),
    [
        ({"is_ended": False, "is_gone": False, "is_event": False}, True, None),
        ({"is_ended": True, "is_gone": False, "is_event": False}, False, "it has fired or ended"),
        ({"is_ended": True, "is_gone": True, "is_event": False}, False, "its schedule is gone"),
        ({"is_ended": False, "is_gone": False, "is_event": True}, True, "not its trigger"),
    ],
    ids=["open", "ended", "gone", "event"],
)
def test_wait_caps(kwargs, can_edit, edit_words):
    caps = wait_caps(**kwargs)

    assert caps["can_remove"] is True
    assert caps["can_edit"] is can_edit
    assert (edit_words or "") in (caps["why_not"]["edit"] or "")
    assert (caps["why_not"]["edit"] is None) is (edit_words is None)
