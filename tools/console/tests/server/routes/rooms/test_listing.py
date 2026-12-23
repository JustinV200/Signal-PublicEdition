"""The room list and the provider: the row, failed extras, a dead daemon and the shared read."""

import asyncio
import json

import pytest
from fakes.rooms_samples import (
    CHAT,
    JOIN_STATUS,
    OWN_KEY,
    ROOM,
    ROOMS_LIST,
    TS,
    admin_view,
    standard_room,
    sync_status,
)

from signal_console.rooms.shapes import iso

LAST = "/api/rooms/last-open"
UNREADABLE = "Couldn't read this PC's saved rooms settings."


async def listing(page):
    reply = await page.get("/api/rooms")
    assert reply.status == 200, await reply.text()
    return await reply.json()


async def test_the_standard_room_gives_its_row(rooms_daemon, rooms_page):
    standard_room(rooms_daemon)
    body = await listing(rooms_page)
    assert body["rooms"] == [
        {
            "id": ROOM,
            "name": "Website project",
            "mode": "full_trust",
            "role": "manager",
            "online": 2,
            "members": 3,
            "unread": {"chat": 3, "agent": 0, "mentions": 0, "events": 1},
            "toVote": 1,
            "sharesWaiting": 1,
            "fullAuto": False,
            "standing": {"state": "normal"},
            "lastActivity": iso(TS),
            "unchecked": [],
        }
    ]
    assert (body["toVote"], body["unread"], body["dms"], len(body["invites"])) == (1, 3, [], 1)


@pytest.mark.parametrize(
    ("placed", "is_newest"),
    [({}, lambda at: iso(TS) < at < iso(TS * 2)), ({"placed_ts": TS}, lambda at: at == iso(TS))],
    ids=["capped at now", "when this PC got it"],
)
async def test_pending_rooms_join_and_a_fast_clock_is_capped(
    rooms_daemon, rooms_page, placed, is_newest
):
    standard_room(rooms_daemon)
    member = {**ROOMS_LIST["rooms"][0], "last_activity": None}
    pending = {**member, "id": "d00d" * 16, "name": "Research", "status": "pending"}
    rooms_daemon.answer("/rooms/list", {"rooms": [member, pending]})
    late = {**CHAT[0], "ts": TS * 2, **placed}
    rooms_daemon.answer("/chat/list", {"messages": [late], "next": None, "skipped": 0})
    body = await listing(rooms_page)
    assert is_newest(body["rooms"][0]["lastActivity"])
    assert body["joining"] == [
        {
            "room": "d00d" * 16,
            "name": "Website project",  # the join's own name, over the list's
            "stage": "requested",
            "votesLeft": 1,
            "unchecked": [],
        }
    ]


async def test_a_dead_daemon_is_an_error_even_with_rooms_json(rooms_daemon, rooms_page):
    (rooms_daemon.folder / "rooms.json").write_text(json.dumps({"v": 1, **ROOMS_LIST}))
    await rooms_daemon.stop()
    reply = await rooms_page.get("/api/rooms")
    assert reply.status == 502
    assert (await reply.json())["code"] == "daemon_down"


async def test_readers_share_one_read_until_something_changes(console, rooms_daemon, rooms_page):
    standard_room(rooms_daemon)
    await asyncio.gather(listing(rooms_page), listing(rooms_page))
    assert len(rooms_daemon.bodies("/admin/view")) == 1
    console.services.rooms.changed(ROOM, "list")
    await listing(rooms_page)
    assert len(rooms_daemon.bodies("/admin/view")) == 2


async def test_an_unreadable_ui_file_unsets_only_the_last_room(console, rooms_daemon, rooms_page):
    standard_room(rooms_daemon)
    (console.state_dir / "rooms-ui.json").mkdir()  # there, and can't be read
    assert (await listing(rooms_page))["lastRoom"] is None
    settings = await rooms_page.get("/api/rooms/settings")
    assert settings.status == 502
    assert (await settings.json())["error"] == UNREADABLE
    part = await (await rooms_page.get(f"/api/rooms/{ROOM}?parts=settings")).json()
    assert part["settings"] == {"ok": False, "error": UNREADABLE, "code": "daemon_error"}
    assert (await rooms_page.post(LAST, {"room": OWN_KEY})).status == 200


async def test_the_provider_shows_the_same_list_and_its_links(rooms_daemon, rooms_page):
    standard_room(rooms_daemon)
    page = await (await rooms_page.get("/api/tools/rooms/page")).json()
    assert page["view"] == {"ok": True, "data": await listing(rooms_page)}
    advanced = page["advanced"]["data"]
    assert [link["name"] for link in advanced["links"]] == ["Sam Reyes"]
    assert advanced["roomsFolder"].endswith("Signal Rooms")


GONE_WORDS = "You're no longer in this room."
KICKED_WORDS = "You were removed from this room."
FINISHING = "Finishing your join."
NO_CHECK = "Couldn't check that you're in this room."


@pytest.mark.parametrize(
    ("status", "view", "sync", "stage", "text", "standing", "is_named"),
    [
        ("member", "member", "member", "joined", "You're in.", "normal", False),
        ("member", "kicked", "kicked", "removed", KICKED_WORDS, "removed", False),
        # `out` alone may only mean the room's log can't be read (Amendment 51).
        ("member", "out", "out", "unknown", NO_CHECK, "unknown", True),
        # The view still says we're in, so the page reads again.
        ("member", "member", "kicked", "removed", KICKED_WORDS, "removed", True),
        ("member", "ENDED", "member", "ended", "This room has ended.", "ended", False),
        ("removed", "out", "out", "left", GONE_WORDS, "left", False),
        ("ended", "member", "member", "ended", "This room has ended.", "ended", True),
        ("pending", "member", "member", "syncing", FINISHING, "unknown", True),
        ("member", "pending", "member", "syncing", FINISHING, "unknown", True),
        ("member", "new", "member", "unknown", NO_CHECK, "unknown", True),
        ("member", None, None, "unknown", NO_CHECK, None, None),  # neither could be read
    ],
)
async def test_the_join_and_the_head_give_one_verdict(
    rooms_daemon, rooms_page, status, view, sync, stage, text, standing, is_named
):
    standard_room(rooms_daemon)
    if view:
        # ENDED: the view says the room ended before the list does.
        said = {"ended": True} if view == "ENDED" else {"own_status": view}
        rooms_daemon.answer("/admin/view", admin_view(index_status=status, **said))
        row = {**sync_status()["rooms"][0], "own_status": sync}
        rooms_daemon.answer("/sync/status", {"rooms": [row]})
    else:
        rooms_daemon.fail("/admin/view", 500)
        rooms_daemon.fail("/sync/status", 500)
    rooms_daemon.answer("/rooms/list", {"rooms": [{**ROOMS_LIST["rooms"][0], "status": status}]})
    rooms_daemon.answer("/join/status", {**JOIN_STATUS, "stage": "joined", "text": "You're in."})
    body = await (await rooms_page.get(f"/api/rooms/{ROOM}/join")).json()
    assert (body["stage"], body["text"]) == (stage, text)
    if standing:
        head = (await (await rooms_page.get(f"/api/rooms/{ROOM}?parts=head")).json())["head"]
        assert head["standing"]["state"] == standing
        assert ("standing" in head["unchecked"]) == is_named
        is_member = standing == "normal"
        assert any(head["you"]["canAct"].values()) == is_member
        assert (head["yourMode"] != "chat_only") == is_member


@pytest.mark.parametrize(
    ("row", "stage"),
    [({"status": "ended", "folder": 7}, "ended"), ({"status": "archived"}, "unknown")],
)
async def test_an_unreadable_row_never_leaves_a_join_as_joined(
    rooms_daemon, rooms_page, row, stage
):
    standard_room(rooms_daemon)
    # The view reads the same file, so it says the same status.
    rooms_daemon.answer("/admin/view", admin_view(index_status=row["status"]))
    rooms_daemon.answer("/rooms/list", {"rooms": [{**ROOMS_LIST["rooms"][0], **row}]})
    rooms_daemon.answer("/join/status", {**JOIN_STATUS, "stage": "joined"})
    body = await (await rooms_page.get(f"/api/rooms/{ROOM}/join")).json()
    assert body["stage"] == stage


async def test_a_joining_row_never_says_joined(rooms_daemon, rooms_page):
    standard_room(rooms_daemon)
    pending = {**ROOMS_LIST["rooms"][0], "status": "pending"}
    rooms_daemon.answer("/rooms/list", {"rooms": [pending]})
    rooms_daemon.answer("/join/status", {**JOIN_STATUS, "stage": "joined"})
    assert (await listing(rooms_page))["joining"][0]["stage"] == "syncing"


@pytest.mark.parametrize(("own_status", "is_asked"), [("member", True), ("out", False)])
async def test_only_a_member_is_asked_to_opt_in(rooms_daemon, rooms_page, own_status, is_asked):
    standard_room(rooms_daemon)
    view = admin_view(own_status=own_status, opt_in_needed=True)
    rooms_daemon.answer("/admin/view", view)
    head = (await (await rooms_page.get(f"/api/rooms/{ROOM}?parts=head")).json())["head"]
    assert head["optInNeeded"] is is_asked
