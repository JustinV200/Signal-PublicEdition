"""A room's detail: every part, one failing alone, and calls shared between parts."""

import json

import pytest
from fakes.rooms_samples import (
    AGENT_STATUS,
    FILES,
    JOIN_REQUESTS,
    LOG,
    MEMBER_RELAY,
    ROOM,
    admin_view,
    standard_room,
)

from signal_console.rooms.reads import PART_NAMES

DETAIL = f"/api/rooms/{ROOM}"


async def detail(page, parts):
    reply = await page.get(f"{DETAIL}?parts={','.join(parts)}")
    assert reply.status == 200, await reply.text()
    return await reply.json()


async def test_every_part_of_the_standard_room(rooms_daemon, rooms_page):
    standard_room(rooms_daemon)
    body = await detail(rooms_page, PART_NAMES)
    assert {name: body[name]["ok"] for name in PART_NAMES[1:]} == dict.fromkeys(
        PART_NAMES[1:], True
    )
    head = body["head"]
    assert (head["yourMode"], head["online"], head["memberCount"]) == ("full_trust", 2, 3)
    assert [m["role"] for m in body["members"]["data"]["members"]] == [
        "owner",
        "manager",
        "member",
    ]
    assert body["files"]["data"]["rows"][0]["agent"] == "Mgr: CI"
    assert body["code"]["data"]["work"] is None
    assert len(body["code"]["data"]["sharedFiles"]) == 1
    assert len(rooms_daemon.bodies("/admin/view")) == 1
    assert rooms_daemon.bodies("/sync/status") == [{}]


async def test_an_unknown_role_shows_as_unknown_and_gives_nothing(rooms_daemon, rooms_page):
    standard_room(rooms_daemon)
    view = admin_view()
    view["you"]["role"] = view["members"][0]["role"] = "regent"  # the first row is another's
    rooms_daemon.answer("/admin/view", view)
    body = await detail(rooms_page, ["members"])
    assert body["head"]["you"]["role"] is None
    assert not any(body["head"]["you"]["canAct"].values())
    # The page still lists everyone, the unreadable one last.
    roles = [m["role"] for m in body["members"]["data"]["members"]]
    assert len(roles) == 3 and roles[-1] is None


async def test_one_refused_or_missing_part_fails_alone(rooms_daemon, rooms_page):
    standard_room(rooms_daemon)
    rooms_daemon.refuse("/agent/status", "no route /agent/status")
    body = await detail(rooms_page, ["agent", "skills"])
    assert body["agent"] == {"ok": False, "error": "Not available yet", "code": "not_built"}
    assert body["skills"]["ok"] is True


async def test_a_room_the_daemon_no_longer_has_is_404(rooms_daemon, rooms_page):
    standard_room(rooms_daemon)
    rooms_daemon.refuse("/admin/view", "no such room")
    reply = await rooms_page.get(f"{DETAIL}?parts=members")
    assert reply.status == 404
    assert (await reply.json())["code"] == "no_room"


async def test_a_local_path_in_a_successful_reply_is_replaced(rooms_daemon, rooms_page):
    standard_room(rooms_daemon)
    said = "disk problem: [WinError 32] in use: 'C:\\Users\\me\\secret'"
    row = {**FILES["rows"][0], "note": said}
    rooms_daemon.answer("/files/list", {**FILES, "rows": [row]})
    rooms_daemon.answer("/member_relay/show", {**MEMBER_RELAY, "error": said})
    rooms_daemon.answer("/agent/status", {**AGENT_STATUS, "last_error": said})
    body = await detail(rooms_page, ["files", "settings", "agent"])
    assert "secret" not in json.dumps(body)
    assert body["files"]["data"]["rows"][0]["note"]
    assert body["settings"]["data"]["relay"]["error"]
    assert body["agent"]["data"]["lastError"]


async def test_a_room_that_isnt_open_isnt_an_empty_thread(rooms_daemon, rooms_page):
    standard_room(rooms_daemon)
    rooms_daemon.refuse("/admin/view", "No such room.")
    rooms_daemon.answer("/chat/list", {"messages": [], "next": None, "skipped": 0})
    assert (await rooms_page.get(f"{DETAIL}/thread")).status == 404


async def test_a_room_we_left_isnt_asked_for_shared_files(rooms_daemon, rooms_page):
    standard_room(rooms_daemon)
    rooms_daemon.answer("/admin/view", admin_view(own_status="out", index_status="removed"))
    rooms_daemon.refuse("/files/list", "you aren't a member of that room")
    code = (await (await rooms_page.get(f"{DETAIL}?parts=code")).json())["code"]["data"]
    assert (code["sharedFiles"], code["unchecked"]) == ([], [])


@pytest.mark.parametrize(
    ("placed", "dropped", "waiting", "counts", "left_out"),
    [
        (99, 0, 0, None, 0),
        (89, 5, 5, None, 5),  # waiting rows are sent but never shown
        (95, 0, 5, None, None),  # a full page: there may be more
        (95, 0, 5, (95, 0, 10), 10),
        (90, 7, 3, (90, 7, 3), 3),
        (90, 7, 3, (200, 7, 3), 113),
        (2, 0, 0, (200, "7", 0), None),
    ],
)
async def test_history_says_how_much_is_left_out(
    rooms_daemon, rooms_page, placed, dropped, waiting, counts, left_out
):
    standard_room(rooms_daemon)
    states = ["placed"] * placed + ["dropped"] * dropped + ["waiting"] * waiting
    log = {"rows": [{**LOG["rows"][0], "state": state} for state in states]}
    if counts:
        log["counts"] = dict(zip(("placed", "dropped", "waiting"), counts, strict=True))
    rooms_daemon.answer("/admin/log", log)
    history = (await (await rooms_page.get(f"{DETAIL}?parts=history")).json())["history"]["data"]
    assert (len(history["rows"]), history["leftOut"]) == (placed + dropped, left_out)


async def test_the_thread_takes_names_from_presence_when_the_view_fails(rooms_daemon, rooms_page):
    standard_room(rooms_daemon)
    rooms_daemon.fail("/admin/view", 500)
    body = await (await rooms_page.get(f"{DETAIL}/thread")).json()
    names = {message["authorName"] for message in body["messages"]}
    assert "Sam Reyes" in names


async def test_a_request_with_an_unknown_via_isnt_offered(rooms_daemon, rooms_page):
    standard_room(rooms_daemon)
    request = {**JOIN_REQUESTS["requests"][0], "via": "new"}
    rooms_daemon.answer("/join/requests", {"requests": [request]})
    part = (await detail(rooms_page, ["members"]))["members"]["data"]
    assert (part["pending"], part["unchecked"]) == (None, ["pending"])
