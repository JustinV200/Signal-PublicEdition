"""summarize: one line of words for an item, for `scheduler list` and `show`."""

from signal_scheduler.actions import action_kind
from signal_scheduler.triggers import trigger_kind


def summarize(item: dict) -> str:
    """The item in one line, for a stored (validated) item.

    Example: s-1a2b3c4d  Weekdays at 8:00 AM: prompt to main (owner, made by main),
    with " [paused]" on the end when it's paused.
    """
    trigger = trigger_kind(item["trigger"]["kind"])
    action = action_kind(item["action"]["kind"])
    when = trigger.describe(item["trigger"]) if trigger else item["trigger"]["kind"]
    what = action.describe(item["action"]) if action else item["action"]["kind"]
    name = f' "{item["name"]}"' if item.get("name") else ""
    paused = " [paused]" if item.get("paused") else ""
    return (
        f"{item['id']}{name}  {when}: {what} "
        f"({item['owner']}, made by {item['created_by']}){paused}"
    )
