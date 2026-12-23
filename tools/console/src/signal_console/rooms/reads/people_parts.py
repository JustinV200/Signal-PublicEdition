"""The detail parts about people: members, join codes, history and join reports.

Part of rooms/reads.
"""

from typing import Any

from signal_console.rooms.reads.calls import (
    RoomReads,
    checked,
    is_count,
    misfit,
    page_json,
    shaped,
    shaped_or_none,
    together,
)
from signal_console.rooms.reads.features import NO_REQUESTS
from signal_console.rooms.shapes import (
    history_rows,
    join_code,
    join_request,
    member,
    member_report,
    names_of,
    people,
)

HISTORY_LIMIT = 100
LOG_KINDS = ("placed", "dropped", "waiting")
ROLE_ORDER = {"owner": 0, "manager": 1, "member": 2, None: 3}  # None: couldn't read it


async def members_part(reads: RoomReads) -> dict[str, Any]:
    """MembersPart: owner first, then managers, then members."""
    view, presence, requests = await together(
        reads.view(),
        reads.maybe("/presence/view"),
        reads.maybe("/join/requests", if_missing=NO_REQUESTS),
    )

    def members(seen: dict[str, Any] | None) -> list[dict[str, Any]]:
        built = shaped(view, "members", member, view["you"]["key"], seen)
        # Stable: the view's order within a role.
        return sorted(built, key=lambda row: ROLE_ORDER[row["role"]])

    return page_json(
        # The list itself is the view's; only `online` and `lastSeen` in it are presence's.
        members=checked(members, presence, name="online"),
        pending=checked(lambda r: shaped_or_none(r, "requests", join_request), requests),
        kicked=people(view["kicked"], with_role=False),
    )


async def codes_part(reads: RoomReads) -> dict[str, Any]:
    """The join codes still open."""
    codes = shaped(await reads.get("/join/codes"), "codes", join_code)
    return {"codes": [code for code in codes if code["secondsLeft"] > 0]}


async def history_part(reads: RoomReads) -> dict[str, Any]:
    """HistoryPart: the log's entries, in words."""
    log, view = await together(reads.get("/admin/log", limit=HISTORY_LIMIT), reads.view())
    shown = history_rows(log["rows"], names_of(view))
    return {"rows": shown, "leftOut": _left_out(log, len(shown))}


def _left_out(log: dict[str, Any], shown: int) -> int | None:
    """How many entries aren't shown; None when some may be missing and we can't tell.

    `counts` (contract Amendment 26) covers the whole log. An older daemon doesn't send it.
    """
    sent, counts = len(log["rows"]), log.get("counts")  # waiting rows are sent, not shown
    if counts is not None:
        if misfit(counts, dict.fromkeys(LOG_KINDS, is_count)):
            return None
        return max(0, sum(counts[kind] for kind in LOG_KINDS) - shown)
    return None if sent >= HISTORY_LIMIT else sent - shown


async def reports_part(reads: RoomReads) -> dict[str, Any]:
    """The other members' join reports."""
    found = await reads.get_list("/report/list")
    return page_json(reports=checked(lambda r: shaped(r, "reports", member_report), found))
