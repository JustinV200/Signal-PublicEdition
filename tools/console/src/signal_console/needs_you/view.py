"""The Needs you list: the brief's open, awake waits with their ask and logger, for Home."""

from datetime import datetime
from typing import Any

from signal_brief import BriefPaths, compose

from signal_console.server.tool_pages.comms import entry_view
from signal_console.server.tool_pages.frame import clean_text

# needs_you is in the tens; the page says "and N more" past this.
MAX_ITEMS = 100
OPTION_CHARS = 40


def needs_you_view(paths: BriefPaths, now: datetime) -> dict[str, Any]:
    """The open, non-stale, awake waits (compose's order) with their ask and logger.

    Returns:
        `{items, count, more, snoozed: {count, next_until}}`; `count` is the brief's own
        needs-you count, `more` how many items past MAX_ITEMS were cut.

    Raises:
        BriefLogError: The log or bookmark couldn't be read.
    """
    brief = compose(paths, now=now)
    waits = [entry for entry in brief.items if entry.content.kind == "waiting"]
    items = [
        entry_view(entry) | {"ask": _ask_view(entry.content.ask), "logger": entry.content.logger}
        for entry in waits[:MAX_ITEMS]
    ]
    soonest = brief.snoozed[0].snoozed_until if brief.snoozed else None
    return {
        "items": items,
        "count": brief.needs_you,
        "more": max(0, len(waits) - MAX_ITEMS),
        "snoozed": {
            "count": len(brief.snoozed),
            "next_until": soonest.isoformat(timespec="seconds") if soonest else None,
        },
    }


def _ask_view(ask: dict[str, Any] | None) -> dict[str, Any] | None:
    """The ask as the page gets it: options cleaned (they may come from outside text)."""
    if ask is None:
        return None
    view: dict[str, Any] = {"type": ask["type"]}
    if "options" in ask:
        view["options"] = [clean_text(option, OPTION_CHARS) for option in ask["options"]]
    if ask.get("decline") is True:  # the ask takes `Decline to answer` (brief's shape)
        view["decline"] = True
    return view
