"""WaitChange: what an edit of an open wait changes (spec 7.18), and when it can't be made."""

from dataclasses import dataclass
from typing import Any

from claude_sessions.daemon.waits.ending import TIME_KIND, ending_run, is_time_wait
from claude_sessions.daemon.waits.items import once_after
from claude_sessions.daemon.waits.store import Wait

ENDED_WORDS = "This wait has already fired or ended; make a new one instead."


@dataclass(frozen=True)
class WaitChange:
    """What an edit changes: at least one field, and not both in_minutes and trigger.

    Attributes:
        what: New words (also the message the agent gets when the wait fires).
        in_minutes: Move the check to once after this many minutes from now.
        trigger: A scheduler trigger object instead (a time or event trigger).
    """

    what: str | None = None
    in_minutes: int | None = None
    trigger: dict[str, Any] | None = None

    def problem(self) -> str | None:
        """Why this change can't be made, in words, or None when it can."""
        if self.what is None and self.in_minutes is None and self.trigger is None:
            return "Say what to change: what, in_minutes or trigger."
        if self.in_minutes is not None and self.trigger is not None:
            return "Give at most one of in_minutes and trigger."
        return None

    def new_trigger(self, now_s: float) -> dict[str, Any] | None:
        """The trigger to send: once after in_minutes from now_s, the given one, or None."""
        if self.in_minutes is None:
            return self.trigger
        return once_after(now_s, self.in_minutes)


def over_reason(
    items: list[dict[str, Any]], runs: list[dict[str, Any]], wait: Wait, trigger: dict | None
) -> str | None:
    """Why the wait can't be edited to `trigger` (None: keep its own), or None when it can.

    The item must still exist and not be over: not `ended`, and no run in `runs` that ended
    the wait. An event wait can't become a timed one, because its old skipped runs would end it.
    """
    item = next((item for item in items if item.get("id") == wait.item_id), None)
    if item is None:
        return "This wait's schedule is gone."
    if item.get("ended") or ending_run(wait, runs):
        return ENDED_WORDS
    if trigger and trigger.get("kind") == TIME_KIND and not is_time_wait(wait):
        return "An event wait can't become a timed one; cancel it and make a new one."
    return None
