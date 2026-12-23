"""The activity rows a change between two reads of the trading page implies.

Pure apart from writing rows: it compares the last view with the new one (books matched by
name) and says only what changed. A book missing on either side writes nothing, and a read
from the config (daemon down) can only change the daemon row.
"""

from typing import Any

from signal_console.server.tool_pages.frame import ToolActivity

USAGE_ON = "usage out: open trades follow their usage-out actions"
USAGE_OFF = "usage out ended"


def _daemon(view: dict[str, Any]) -> str | None:
    return view["check"].get("daemon")


def record_changes(activity: ToolActivity, old: dict[str, Any], new: dict[str, Any]) -> None:
    """Write a row for each change from `old` to `new`, in the design's order."""
    if _daemon(old) != _daemon(new) and _daemon(new) in ("up", "down"):
        activity.record("daemon", f"daemon {_daemon(new)}")
    if old["source"] != "daemon" or new["source"] != "daemon":
        return
    pairs = _matched(old, new)
    for before, after in pairs:
        if not before.get("halted") and after.get("halted"):
            activity.record("halted", f"{after['name']} halted (drawdown limit)")
    for before, after in pairs:
        if bool(before.get("paused")) != bool(after.get("paused")):
            word = "paused" if after.get("paused") else "resumed"
            activity.record(word, f"{after['name']} {word}")
    if old["usage_out"] != new["usage_out"]:
        activity.record("usage", USAGE_ON if new["usage_out"] else USAGE_OFF)
    for before, after in pairs:
        if before.get("last_error") and not after.get("last_error"):
            activity.record("cleared", f"{after['name']}: last error cleared")


def _matched(
    old: dict[str, Any], new: dict[str, Any]
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """(old book, new book) for each name on both sides."""
    before = {book["name"]: book for book in old["books"]}
    return [(before[book["name"]], book) for book in new["books"] if book["name"] in before]
