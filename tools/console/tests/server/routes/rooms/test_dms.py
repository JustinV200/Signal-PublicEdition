"""Direct messages through the reads: the list, one's head, its names and its read mark."""

import pytest
from fakes.rooms_samples import (
    CHAT,
    DM_OLDER,
    DM_REQUEST,
    DM_ROOM,
    SAM_KEY,
    TS,
    dm_listed,
    message,
    presence_view,
    standard_room,
)

from signal_console.rooms.shapes import iso

ONE = f"/api/rooms/{DM_ROOM}"
REFUSED = "Not available in a direct message."


def _direct(daemon, **changes) -> None:
    """A daemon with one direct message: /admin/view and /events/list refuse its id."""
    standard_room(daemon)
    daemon.answer("/dm/list", {"dms": [dm_listed(**changes)], "requests": [DM_REQUEST]})
    daemon.refuse("/admin/view", REFUSED)
    daemon.refuse("/events/list", REFUSED)


@pytest.mark.parametrize(
    ("changes", "asked", "shown"),
    [
        ({"state": "waiting"}, DM_ROOM, ("waiting", None)),
        ({}, DM_ROOM, ("open", True)),
        ({"state": "ended"}, DM_ROOM, ("ended", None)),
        ({"older": [DM_OLDER], "folder": True, "them": True}, DM_OLDER, ("ended", None)),
    ],
    ids=["waiting", "open", "ended", "earlier conversation"],
)
async def test_the_head_of_a_direct_message(rooms_daemon, rooms_page, changes, asked, shown):
    _direct(rooms_daemon, **changes)
    reply = await rooms_page.get(f"/api/rooms/{asked}")
    head = (await reply.json())["head"]
    assert (head["kind"], head["standing"], head["dm"]["id"]) == ("dm", {"state": "normal"}, asked)
    assert (head["dm"]["state"], head["dm"]["online"]) == shown
    assert head["dm"]["person"]["keyShort"]
    if asked == DM_OLDER:  # nothing of the current one's is claimed for it
        assert (head["dm"]["folder"], head["dm"]["them"], head["dm"]["current"]) == (
            False,
            False,
            DM_ROOM,
        )


async def test_an_id_that_isnt_listed_and_a_failed_list_are_never_a_state(rooms_daemon, rooms_page):
    _direct(rooms_daemon)
    unknown = await rooms_page.get(f"/api/rooms/{'ee' * 32}")
    assert (await unknown.json())["code"] == "no_room"
    rooms_daemon.fail("/dm/list", 500)
    assert (await rooms_page.get(ONE)).status == 502


async def test_the_list_shows_them_or_says_it_couldnt(rooms_daemon, rooms_page, console):
    _direct(rooms_daemon, state="open")
    body = await (await rooms_page.get("/api/rooms")).json()
    row = body["dms"][0]
    assert (row["id"], row["online"], row["lastSeen"]) == (DM_ROOM, True, iso(TS))
    assert (body["dmsBuilt"], body["dmRequests"][0]["person"]["name"]) == (True, "Jo Park")

    console.services.rooms.listing_hold.drop()
    rooms_daemon.fail("/dm/list", 500)
    body = await (await rooms_page.get("/api/rooms")).json()
    assert (body["dms"], body["dmsBuilt"]) == ([], True)
    assert {"dms", "dmRequests"} <= set(body["unchecked"])

    console.services.rooms.listing_hold.drop()
    rooms_daemon.refuse("/dm/list", "no route /dm/list")
    body = await (await rooms_page.get("/api/rooms")).json()
    assert body["dmsBuilt"] is False and "dms" not in body["unchecked"]


async def test_whoever_left_is_still_named(rooms_daemon, rooms_page):
    _direct(rooms_daemon, state="ended")
    alone = presence_view()["members"][:1]
    rooms_daemon.answer("/presence/view", presence_view(members=alone))
    said = {"messages": [message("c1" * 32, SAM_KEY, "Bye.")], "next": None, "skipped": 0}
    rooms_daemon.answer("/chat/list", said)
    page = await (await rooms_page.get(f"{ONE}/thread")).json()
    assert page["messages"][0]["authorName"] == "Sam Reyes"


async def test_the_read_mark_stops_after_the_seen_line(rooms_daemon, rooms_page):
    _direct(rooms_daemon)
    rooms_daemon.answer("/presence/read", {})
    reply = await rooms_page.post(f"{ONE}/read", {"thread": "chat", "hash": CHAT[0]["hash"]})
    assert (await reply.json())["ok"] is True
    assert len(rooms_daemon.bodies("/presence/read")) == 1
    assert rooms_daemon.bodies("/events/read") == []
