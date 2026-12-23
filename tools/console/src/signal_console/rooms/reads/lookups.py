"""The single reads: settings, people, tools, join, summary, skill, preview and Advanced.

Part of rooms/reads.
"""

import math
import re
from collections.abc import Mapping
from pathlib import PurePath
from typing import Any

from signal_console.rooms import (
    RoomIndex,
    RoomsService,
    bad_request,
    is_hex,
    no_room,
    only_fields,
    room_index,
    text_field,
)
from signal_console.rooms.reads.calls import (
    NONE,
    Answer,
    ExtraLimits,
    RoomReads,
    checked,
    page_json,
    rows,
    saved_ui,
    shaped,
    sync_row,
    together,
)
from signal_console.rooms.shapes import (
    NAME_CHARS,
    SKILL_NAME_CHARS,
    TEXT_CHARS,
    action_preview,
    join_state,
    join_summary,
    known_person,
    line,
    membership,
    names_of,
    own_words,
    payer_to_daemon,
    presence_rows,
    room_summary,
    rooms_settings,
    skill_review,
)

OP_PATTERN = re.compile(r"[a-z_]{1,40}")
# No recovery code: a preview never needs one, so it can't be sent here by mistake.
PREVIEW_FIELDS = ("member", "to", "mode", "grant", "powers", "key", "value")
# A finished join whose `membership` isn't member -> the join stage and words it then has.
# `left` may be a leave or a kick the list can't tell apart, so its words claim neither.
NOT_IN = {
    "removed": ("removed", "You were removed from this room."),
    "left": ("left", "You're no longer in this room."),
    "ended": ("ended", "This room has ended."),
    "pending": ("syncing", "Finishing your join."),
    "unknown": ("unknown", "Couldn't check that you're in this room."),
}
SUMMARY_PATHS = {"join": "/join/summary", "opt_in": "/admin/opt_in/summary"}


async def read_settings(service: RoomsService) -> dict[str, Any]:
    """RoomsSettings; both daemon reads are required."""
    reads = RoomReads(service.client)
    status, presence = await together(reads.get("/status"), reads.get("/presence/settings"))
    return rooms_settings(status, presence, await saved_ui(service))


async def read_people(service: RoomsService, room: str | None) -> dict[str, Any]:
    """Who could be invited to `room`.

    Raises:
        RoomsError: `no_room` without one, or the read failed.
    """
    if not is_hex(room, 64):
        raise no_room()
    reply = await RoomReads(service.client, room).get("/join/invite/people")
    return {"people": shaped(reply, "people", known_person)}


async def read_tools(service: RoomsService) -> dict[str, Any]:
    """What the access picks choose from; the names are sent back, so they're unchanged."""
    reply = await RoomReads(service.client).get("/agent/tools")
    return {key: reply[key] for key in ("builtin", "servers")}


async def read_join(reads: RoomReads) -> dict[str, Any]:
    """JoinState. `joined` is only said to a member (`membership`, Amendment 34).

    Raises:
        RoomsError: `no_room` when the list is whole and lacks the room: gone from this PC.
    """
    state = join_state(await reads.get("/join/status"))
    if state["stage"] != "joined":
        return state
    room = reads.room or ""
    entry = (await room_index(reads.client)).find(room)
    extras = reads.limited(ExtraLimits())
    view, sync = await together(extras.maybe("/admin/view"), extras.maybe("/sync/status"))
    seen = view.hint(lambda reply: reply)
    row = sync.hint(lambda reply: sync_row(reply, room))
    verdict = membership(*own_words(entry.status if entry else None, seen, row))
    if verdict != "member":
        state["stage"], state["text"] = NOT_IN[verdict]
    return state


async def read_summary(reads: RoomReads, purpose: str | None) -> dict[str, Any]:
    """What you agree to before joining (`join`) or opting in (`opt_in`)."""
    if purpose not in SUMMARY_PATHS:
        raise bad_request("for must be join or opt_in")
    reply = await reads.get(SUMMARY_PATHS[purpose])
    if purpose == "opt_in":  # a bare Summary
        return {"ready": True, "summary": room_summary(reply)}
    if reply.get("ready") is not True:
        return {"ready": False, "text": line(reply.get("text"), TEXT_CHARS)}
    return {"ready": True, "summary": join_summary(reply)}


async def read_skill(reads: RoomReads, query: Mapping[str, str]) -> dict[str, Any]:
    """A room skill's files, in the import review's shape."""
    name = text_field(query, "name", SKILL_NAME_CHARS)
    review = await reads.get("/skills/review", name=name)
    view = await reads.limited(ExtraLimits()).maybe("/admin/view")
    return skill_review(review, view.hint(lambda reply: (reply or {}).get("name")))


async def read_preview(reads: RoomReads, body: Mapping[str, Any]) -> dict[str, Any]:
    """ActionPreview for `{op, fields}`; anything else is a `bad_request`."""
    only_fields(body, ("op", "fields"))
    op, fields = body.get("op"), body.get("fields", {})
    if not isinstance(op, str) or not OP_PATTERN.fullmatch(op):
        raise bad_request("op must be a name of lowercase letters and underscores")
    if not isinstance(fields, dict):
        raise bad_request("fields must be a JSON object")
    only_fields(fields, PREVIEW_FIELDS)
    if fields.get("key") == "payer" and "value" in fields:
        fields = {**fields, "value": payer_to_daemon(fields["value"])}
    reply = await reads.get("/admin/preview", op=op, fields=fields)
    view = await reads.limited(ExtraLimits()).maybe("/admin/view")
    return action_preview(reply, view.hint(names_of))


def _link(row: dict) -> dict[str, Any]:
    """RoomLink from a /links row."""
    path, rtt = row.get("path"), row.get("rtt_ms")
    return {
        "name": line(row.get("name"), NAME_CHARS) or "someone",
        "path": path if path in ("direct", "relay") else None,
        "relay": line(row.get("relay"), TEXT_CHARS) or None,
        # A finite number only: Infinity isn't JSON.
        "rttMs": rtt if type(rtt) in (int, float) and 0 <= rtt < math.inf else None,
    }


async def _presence_of_rooms(
    service: RoomsService, index: Answer, limits: ExtraLimits
) -> list[Answer]:
    """/presence/view of every room we're in."""
    entries = index.hint(lambda found: found.entries if found else ())
    return await together(
        *(
            RoomReads(service.client, entry.id).limited(limits).maybe("/presence/view")
            for entry in entries
            if entry.status == "member"
        )
    )


def _online_links(_index: Any, *replies: dict[str, Any] | None) -> list[dict[str, Any]]:
    """One row per other member online in any room, each key once (Q25)."""
    online: dict[str, str] = {}
    for reply in replies:
        names = names_of(reply)  # presence rows carry key, name and fingerprint too
        mine = {row.get("key") for row in rows(reply, "members") if row.get("you") is True}
        for seen in presence_rows((reply or {}).get("members")):
            if seen["online"] and seen["key"] not in mine:
                who = names.get(seen["key"])
                online.setdefault(seen["key"], who.name if who else "someone")
    return [{"name": name, "path": None, "relay": None, "rttMs": None} for name in online.values()]


def _rooms_folder(index: RoomIndex | None) -> str | None:
    """The folder every room's folder is in, or None when there is no such one."""
    entries = index.entries if index else ()
    folders = {str(PurePath(entry.folder).parent) for entry in entries if entry.folder}
    return folders.pop() if len(folders) == 1 else None


async def read_advanced(service: RoomsService) -> dict[str, Any]:
    """RoomsAdvanced; /status is required, and every other read is an extra under one limit."""
    reads = RoomReads(service.client)
    status = await reads.get("/status")
    limits = ExtraLimits()  # one for all rooms, so a hung route can't fill the read slots
    extras = reads.limited(limits)
    index, linked = await together(extras.maybe_index(), extras.maybe("/links", if_missing=NONE))
    if linked is NONE:  # no such route yet: who is online, without how
        links = checked(_online_links, index, *await _presence_of_rooms(service, index, limits))
    else:
        links = checked(lambda reply: [_link(row) for row in rows(reply, "links")], linked)
    return page_json(
        keyFull=line(status["fingerprint"], NAME_CHARS),
        nodeId=line(status["node_id"], NAME_CHARS),
        roomsFolder=checked(_rooms_folder, index),
        links=links,
    )
