"""One room as we stand in it: what we may do, its standing, its history and an action preview.

Part of rooms/shapes/room. All of it is for display; the daemon decides what is allowed.
"""

from typing import Any

from signal_console.rooms.shapes.fields import (
    NAME_CHARS,
    hex_or_none,
    is_on,
    iso,
    kept,
    line,
    lines,
    mode_of,
    number,
    obj,
    rows,
    text_or_none,
)
from signal_console.rooms.shapes.people import UNKNOWN_NAME, Named, key_short, person, role_of
from signal_console.rooms.shapes.room.membership import own_key, own_row
from signal_console.rooms.shapes.told import NOT_SHOWN, MayBeEmpty, is_told

# `you.can` in the daemon's view -> RoomCan; `invite` is worked out here (contract 4.6).
CAN_FIELDS = {
    "kick_members": "kickMembers",
    "kick_managers": "kickManagers",
    "promote_demote": "promoteDemote",
    "grants": "grants",
    "powers": "powers",
    "settings": "settings",
    "mode": "mode",
    "end": "end",
    "transfer": "transfer",
    "clear": "clear",
}
# What each log op did, after the author's name. No target is named (Q11).
OP_WORDS = {
    "approve": "approved a join request",
    "clear": "cleared the room agent's conversation",
    "code_create": "made a join code",
    "code_revoke": "revoked a join code",
    "create": "made the room",
    "demote": "made a manager a plain member",
    "deny": "denied a join request",
    "device_rebind": "moved to another device",
    "end": "ended the room",
    "grant": "changed a member's grants",
    "invite": "invited someone",
    "invite_accept": "accepted an invite",
    "join_request": "asked to join",
    "kick": "removed a member",
    "leave": "left the room",
    "manager_powers": "changed a manager's powers",
    "mode_change": "changed the room's mode",
    "opt_in": "opted in to the room's mode",
    "override": "overrode the votes on a join request",
    "promote": "made a member a manager",
    "recovery_commit": "saved a new recovery key",
    "reinstate": "reinstated a member",
    "revoke": "changed a member's grants",
    "rotate_owner_key": "replaced the owner key",
    "setting": "changed a room setting",
    "step_down": "stepped down as owner",
    "transfer": "handed the room to another member",
}
OP_CHARS = 40
INCOMPLETE = (
    "This can't show everything it would do, so it can't be confirmed. "
    "Restart Signal's console and rooms, then try again."
)
PREVIEW_LINE_CHARS = 1000  # a title, line or reason longer than this makes it unusable


def room_can(view: object, verdict: str) -> dict[str, bool]:
    """RoomCan from an /admin/view reply; all False unless `verdict` (`membership`) is member
    and our own role can be read."""
    view = obj(view)
    is_known = verdict == "member" and role_of(obj(view.get("you")).get("role")) is not None
    mine = own_row(view) if is_known else None
    allowed = obj(obj(view.get("you")).get("can")) if mine else {}
    can = {ours: is_on(allowed.get(theirs)) for theirs, ours in CAN_FIELDS.items()}
    mine = mine or {}
    role = mine.get("role")
    can["invite"] = (
        role == "owner"
        or (role == "manager" and "invite" in lines(mine.get("powers")))
        or "invite" in lines(mine.get("grants"))
    )
    return can


def your_mode(view: object, sync_row: object, verdict: str) -> str | None:
    """Our own mode: from the sync row, else our member row, else the room's.

    Only a missing mode falls through to the next source; an unknown one reads as Chat only,
    and so does anything when `verdict` (`membership`) isn't member.
    """
    if verdict != "member":
        return "chat_only"
    view = obj(view)
    for source, field in (
        (obj(sync_row), "own_mode"),
        (own_row(view) or {}, "mode"),
        (view, "mode"),
    ):
        if mode := mode_of(source.get(field)):
            return mode
    return None


def last_synced(sync_row: object) -> str | None:
    """The newest successful pull from a member's machine, None when there was none."""
    unreadable = iso(None)  # one bad time mustn't hide the good ones
    stamps = [
        iso(peer.get("last_pull_ok"))
        for peer in rows(obj(sync_row).get("peers"))
        if peer.get("kind") == "member"
    ]
    return max((stamp for stamp in stamps if stamp != unreadable), default=None)


def _has_link(own: str | None, sync_row: object, presence: object) -> bool:
    """Whether another member's machine is connected, by the sync row, else by presence."""
    if sync_row is not None:
        return any(
            peer.get("kind") == "member" and is_on(peer.get("online"))
            for peer in rows(obj(sync_row).get("peers"))
        )
    return any(
        is_on(row.get("online")) and row.get("key") != own and not is_on(row.get("you"))
        for row in rows(obj(presence).get("members"))
    )


def standing(verdict: str, view: object, sync_row: object, presence: object) -> dict:
    """The room's Standing; only a member can be fine (no_link, below_mode or normal).

    Args:
        verdict: `membership` of this room's `own_words`.
        view: The /admin/view reply, or None.
        sync_row: This room's row of /sync/status, or None.
        presence: The /presence/view reply, or None.
    """
    if verdict in ("removed", "ended"):
        # The daemon never says who did it or when (Amendment 49).
        return {"state": verdict, "at": None}
    if verdict == "left":
        return {"state": "left"}
    if verdict != "member":
        return {"state": "unknown"}
    view = obj(view)
    own = own_key(view)
    others = [row for row in rows(view.get("members")) if row.get("key") != own]
    if others and not _has_link(own, sync_row, presence):
        return {"state": "no_link", "lastSynced": last_synced(sync_row)}
    room_mode = mode_of(view.get("mode"))
    mine = your_mode(view, sync_row, verdict)
    if room_mode and mine != room_mode:
        return {"state": "below_mode", "yourMode": mine}
    return {"state": "normal"}


def _history_row(row: dict, names: dict[str, Named]) -> dict[str, Any] | None:
    entry, state = hex_or_none(row.get("hash")), row.get("state")
    key = hex_or_none(row.get("author"))
    if entry is None or key is None or state not in ("placed", "dropped"):
        return None
    short = key_short(row.get("fingerprint"))
    known = names.get(key)
    shown = (known.name if known else short) or UNKNOWN_NAME
    op = line(row.get("op"), OP_CHARS)
    author = {"key": key, "fingerprint": row.get("fingerprint")}
    # `names` holds the short key for people who gave no name; a Person's name is None then.
    author["name"] = known.name if known and known.name != short else None
    return {
        "id": entry,
        "at": iso(row.get("ts")),
        "by": person(author, with_role=False),
        "op": op,
        "words": f"{shown} {OP_WORDS.get(op, 'made a change')}",
        "dropped": None if state == "placed" else line(row.get("reason")) or "not counted",
    }


def history_rows(log_rows: object, names: dict[str, Named]) -> list[dict[str, Any]]:
    """HistoryRow for each placed or dropped row of /admin/log, in the daemon's order."""
    return kept(log_rows, _history_row, names)


def _void_told(shown: dict[str, Any], sent: dict[str, Any]) -> dict[str, Any]:
    """What a voided entry's row tells, in the daemon's fields."""
    return {
        "hash": shown["id"],
        "op": shown["op"],
        "author": shown["by"]["key"],
        "fingerprint": shown["by"]["keyFull"],
        # Not read back from `at`: a time past year 9999 shows as 1970, and refusing it would let
        # whoever stole the owner key block the rotate that shuts them out.
        "ts": number(sent.get("ts")),
        "state": "placed",
        # Marks one that fell with another member's: the row names its author, and a line counts
        # them. So it isn't shown, but the daemon must say it.
        "depends": sent.get("depends") is True,
        **dict.fromkeys(("seq", "parent", "index", "reason"), NOT_SHOWN),
    }


def action_preview(raw: object, names: dict[str, Named]) -> dict[str, Any]:
    """ActionPreview from an /admin/preview reply.

    `allowed` None means "checked later". It is False, with `INCOMPLETE`, unless the page tells
    the whole preview; one the daemon already refused keeps its reason.
    """
    source = obj(raw)
    allowed, sent_voids = source.get("allowed"), rows(source.get("voids"))
    shown = {
        "op": line(source.get("op"), OP_CHARS),
        "allowed": allowed if allowed is None or isinstance(allowed, bool) else False,
        "reason": text_or_none(source.get("reason"), PREVIEW_LINE_CHARS),
        "needsDialog": source.get("needs_dialog") is not False,
        "title": line(source.get("title"), PREVIEW_LINE_CHARS),
        # Whom it is about: names in the lines are self-chosen, and may show nothing at all.
        "fingerprint": text_or_none(source.get("fingerprint"), NAME_CHARS),
        "lines": lines(source.get("lines"), PREVIEW_LINE_CHARS),
        "voids": history_rows(sent_voids, names),
    }
    # TODO: tell RotatePlan's list too with /adopt/* (adopt-room-plan.md).
    told = {
        "op": shown["op"],
        "allowed": MayBeEmpty(shown["allowed"]),
        "reason": MayBeEmpty(shown["reason"]),
        "needs_dialog": shown["needsDialog"],
        "title": shown["title"],
        "fingerprint": MayBeEmpty(shown["fingerprint"]),
        "lines": MayBeEmpty(shown["lines"]),
        "voids": MayBeEmpty(list(map(_void_told, shown["voids"], sent_voids))),
    }
    if allowed is False or is_told(source, told):
        return shown
    return {**shown, "allowed": False, "reason": INCOMPLETE}
