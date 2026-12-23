"""The one validator: a valid item passes, and each bad field comes back as an error in words."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from signal_scheduler.checks import CheckContext
from signal_scheduler.config import Settings
from signal_scheduler.validate import validate_item

CTX = CheckContext(
    now=datetime(2026, 12, 15, 12, 0, tzinfo=ZoneInfo("America/New_York")),
    settings=Settings(global_runs_per_hour=30, min_interval_minutes=5),
    tz=ZoneInfo("America/New_York"),
)
VALID = {
    "name": "Morning brief",
    "trigger": {"kind": "time", "schedule": "daily", "time": "08:00"},
    "conditions": {"between": {"from": "07:00", "to": "22:00"}, "only_when_away": False},
    "cooldown_minutes": 30,
    "action": {"kind": "prompt_main", "prompt": "brief me"},
    "limits": {"max_runs_per_hour": 2, "end_date": "2027-06-30", "pause_during_sleep": True},
    "owner": "owner",
}


def test_valid_item_passes_and_empty_item_names_required_fields() -> None:
    assert validate_item(VALID, CTX) == {}
    assert set(validate_item({}, CTX)) == {"trigger", "action", "owner"}


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"trigger": {"kind": "time", "schedule": "cron", "cron": "0 25 * * *"}}, "trigger.cron"),
        ({"trigger": {"kind": "time", "schedule": "cron", "cron": "0 8 * *"}}, "trigger.cron"),
        ({"trigger": {"kind": "time", "schedule": "cron", "cron": "0 0 30 2 *"}}, "trigger.cron"),
        ({"trigger": {"kind": "time", "schedule": "cron", "cron": "*/2 * * * *"}}, "trigger.cron"),
        # Regression: 23:58 then 00:00 on adjacent matched days is 2 minutes apart.
        (
            {"trigger": {"kind": "time", "schedule": "cron", "cron": "0,58 0,23 31 * mon"}},
            "trigger.cron",
        ),
        ({"trigger": {"kind": "time", "schedule": "every", "minutes": 4}}, "trigger.minutes"),
        ({"trigger": {"kind": "time", "schedule": "once", "at": "2026-12-01T08:00"}}, "trigger.at"),
        ({"trigger": {"kind": "pigeon"}}, "trigger.kind"),
        # "When main finishes, prompt main" would feed itself.
        ({"trigger": {"kind": "agent_finished", "agent": "main"}}, "trigger.agent"),
        ({"action": {"kind": "prompt_main", "prompt": "x" * 4001}}, "action.prompt"),
        ({"action": {"kind": "tool_command", "command": "rm -rf /"}}, "action.command"),
        ({"action": {"kind": "shell", "line": "ls"}}, "action.kind"),
        ({"limits": {"max_runs_per_hour": 31}}, "limits.max_runs_per_hour"),
        ({"conditions": {"between": {"from": "25:00", "to": "07:00"}}}, "conditions.between.from"),
        ({"name": "n" * 81}, "name"),
        ({"owner": "someone"}, "owner"),
        ({"created_by": "page"}, "created_by"),
    ],
)
def test_bad_field_is_named_in_words(change: dict, field: str) -> None:
    errors = validate_item({**VALID, **change}, CTX)

    assert set(errors) == {field}
    assert errors[field].strip()
