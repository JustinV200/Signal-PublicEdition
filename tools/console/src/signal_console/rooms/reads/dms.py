"""Direct messages in the reads: the list's two groups, and the head of one.

Part of rooms/reads. The daemon refuses /admin/view for a direct message, so what a page
needs of one comes from /dm/list and its presence.
"""

from typing import Any

from signal_console.rooms import no_room
from signal_console.rooms.reads.calls import (
    NONE,
    Answer,
    RoomReads,
    checked,
    page_json,
    rows,
    shaped,
    together,
)
from signal_console.rooms.shapes import dm_request, dm_row


async def dm_list(reads: RoomReads) -> Answer:
    """/dm/list as the list's extra. NONE: this daemon has none, or this client may not ask
    (the phone's), so there is nothing to show."""
    if not reads.client.may("/dm/list"):
        return NONE
    return await reads.maybe("/dm/list", if_missing=NONE)


async def dm_fields(answer: Answer, reads_of: Any) -> dict[str, Any]:
    """The listing's `dms`, `dmRequests` and `dmsBuilt`; `reads_of(room)` reads presence."""
    listed = rows(answer.value, "dms")
    open_rooms = [row["room"] for row in listed if row["state"] == "open"]
    seen = await together(*(reads_of(room).maybe("/presence/view") for room in open_rooms))
    said = (each.hint(lambda reply: reply) for each in seen)
    presence = dict(zip(open_rooms, said, strict=True))
    rows_shown = [dm_row(row, presence.get(row["room"])) for row in listed]
    return {
        "dms": checked(lambda _: rows_shown, answer),
        "dmRequests": checked(lambda reply: shaped(reply, "requests", dm_request), answer),
        "dmsBuilt": answer is not NONE,
    }


def find_dm(reply: dict[str, Any], room: str) -> tuple[dict[str, Any], bool]:
    """The /dm/list row that holds `room`, and whether it is an earlier conversation there.

    Raises:
        RoomsError: `no_room`.
    """
    listed = rows(reply, "dms")
    if row := next((each for each in listed if each["room"] == room), None):
        return row, False
    if row := next((each for each in listed if room in each["older"]), None):
        return row, True
    raise no_room()


def members_of(row: dict[str, Any]) -> dict[str, Any]:
    """The other person as a member list, for names: whoever left is missing from presence."""
    who = {"key": row["person"], "name": row["name"], "fingerprint": row["fingerprint"]}
    return {"members": [who]}


async def read_dm_head(reads: RoomReads) -> dict[str, Any]:
    """RoomHead of a direct message, with its row as `dm`.

    It has no roles, votes or full auto, and `standing` stays `normal`: a room's words for
    "ended" or "left" mustn't show on it, `dm.state` decides.

    Raises:
        RoomsError: `no_room`, or /dm/list failed.
    """
    room = reads.room or ""
    if not reads.client.may("/dm/list"):
        raise no_room()
    reply = await reads.get("/dm/list")
    row, is_older = find_dm(reply, room)
    presence = (await reads.maybe("/presence/view")).hint(lambda seen: seen)
    dm = dm_row(row, presence)
    if is_older:  # the row is about the current one: nothing in it is true of this one
        dm = {
            **dm,
            "id": room,
            "state": "ended",
            "online": None,
            "lastSeen": None,
            "folder": False,
            "you": False,
            "them": False,
            "filesFolder": None,
            "older": [],
            "current": row["room"],
        }
    you = next((each for each in rows(presence, "members") if each.get("you") is True), {})
    return page_json(
        id=room,
        name="Direct message",
        kind="dm",
        mode="chat_only",
        yourMode="chat_only",
        you={"key": you.get("key") or "", "role": None, "canAct": {}},
        online=None,
        memberCount=2,
        lastSynced=None,
        syncing=False,
        fullAuto=False,
        standing={"state": "normal"},
        requests=[],
        suggestions=[],
        optInNeeded=False,
        recoveryCodeWaiting=False,
        sharesWaiting=0,
        folder=dm["filesFolder"],
        dm=dm,
    )
