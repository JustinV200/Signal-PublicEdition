"""Pure builders for the scheduler items behind waits (spec 7.18, D14).

Used by registry.py to make an item (`wait_item`), to time a once trigger (`once_after`) and
to say what an edit changes (`edited_fields`). Nothing here reads a clock or the scheduler.
"""

from datetime import datetime, timedelta
from typing import Any

# The scheduler caps an item name at 80 characters.
MAX_ITEM_NAME_CHARS = 80
AT_FORMAT = "%Y-%m-%dT%H:%M"


def _name_and_action(agent_id: str, what: str) -> dict[str, Any]:
    """The item's name and message_agent action for a wait's words."""
    return {
        "name": f"Wait: {what}"[:MAX_ITEM_NAME_CHARS],
        "action": {"kind": "message_agent", "agent": agent_id, "text": what},
    }


def wait_item(agent_id: str, what: str, trigger: dict[str, Any]) -> dict[str, Any]:
    """The scheduler item behind a wait: owned by the agent, messaging it once."""
    return {
        **_name_and_action(agent_id, what),
        "trigger": trigger,
        "limits": {"max_runs": 1},
        "owner": f"agent:{agent_id}",
    }


def once_after(now_s: float, minutes: int) -> dict[str, Any]:
    """A once trigger `minutes` after `now_s` (epoch seconds), rounded up to the next minute."""
    at = datetime.fromtimestamp(now_s) + timedelta(minutes=minutes)
    if at.second or at.microsecond:
        at = at.replace(second=0, microsecond=0) + timedelta(minutes=1)
    return {"kind": "time", "schedule": "once", "at": at.strftime(AT_FORMAT)}


def edited_fields(
    agent_id: str, what: str | None, trigger: dict[str, Any] | None
) -> dict[str, Any]:
    """The fields an edit sends: new words (name and action) and/or a new trigger.

    Never `owner` or `limits`, so the scheduler keeps them and the wait stays its agent's.
    """
    fields = _name_and_action(agent_id, what) if what is not None else {}
    if trigger is not None:
        fields["trigger"] = trigger
    return fields
