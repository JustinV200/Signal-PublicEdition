"""Pure row edits for the snapshot: merging a read into held rows, and flipping Active."""

from collections.abc import Iterable
from typing import Any

Row = dict[str, Any]


def merge_rows(held: list[Row], fresh: list[Row], keep: set[str], is_full: bool) -> list[Row]:
    """Held rows with a read's rows applied.

    Args:
        held: The rows the cache holds.
        fresh: The rows the read returned.
        keep: Ids whose held row wins (written to after the read started, so the read may
            predate that write).
        is_full: The read covered every tool: its rows and order replace the held ones.
            Otherwise each fresh row replaces the held row of its id (new ids go last).
    """
    if is_full:
        held_by_id = {row.get("id"): row for row in held}
        return [held_by_id.get(r.get("id"), r) if r.get("id") in keep else r for r in fresh]
    fresh_by_id = {r.get("id"): r for r in fresh if r.get("id") not in keep}
    merged = [fresh_by_id.pop(row.get("id"), row) for row in held]
    return merged + list(fresh_by_id.values())


def with_active(rows: list[Row], tools: Iterable[str], is_active: bool) -> list[Row]:
    """New rows with the named tools' `active` set (the rows given aren't changed)."""
    named = set(tools)
    return [{**row, "active": is_active} if row.get("id") in named else row for row in rows]
