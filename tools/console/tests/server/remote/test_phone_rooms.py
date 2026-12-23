"""What the phone gets from the rooms routes: the parts, the trimming, the errors and the cap."""

from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from fakes.fake_rooms_daemon import FakeRoomsDaemon
from fakes.rooms_samples import (
    AGENT_STATUS,
    DM_REQUEST,
    DM_ROOM,
    ROOM,
    TS,
    dm_listed,
    standard_room,
)

from signal_console.rooms.reads import PART_NAMES, read_listing
from signal_console.server.remote.rooms import trimmed

DETAIL = f"/api/rooms/{ROOM}"
CHAT = f"{DETAIL}/chat"
PRIVATE = "C:\\Users\\owner\\rooms\\x"
UNKNOWN = f"the widget broke near {PRIVATE}"  # no row of the error table has these words


@pytest_asyncio.fixture
async def daemon(phone) -> AsyncIterator[FakeRoomsDaemon]:
    fake = FakeRoomsDaemon(phone.console.state_dir / "rooms-daemon")
    standard_room(fake)
    fake.answer("/chat/send", {"hash": "d4" * 32, "ts": TS})
    await fake.start()
    yield fake
    await fake.stop()


async def get(phone, path: str) -> tuple[int, dict]:
    headers = phone.headers(token=await phone.sign_in())
    response = await phone.client.get(path, headers=headers)
    return response.status, await response.json()


async def post(phone, path: str, body: dict) -> tuple[int, dict]:
    headers = phone.headers(token=await phone.sign_in(), is_post=True)
    response = await phone.client.post(path, json=body, headers=headers)
    return response.status, await response.json()


@pytest.mark.parametrize(
    "parts",
    [*sorted(set(PART_NAMES) - {"head", "members", "agent"}), "members,files", "files,files", "x"],
)
async def test_any_other_part_is_refused_before_a_read(phone, daemon, parts):
    status, body = await get(phone, f"{DETAIL}?parts={parts}")
    assert (status, body["error"]) == (403, "That part is only on the PC.")
    assert daemon.calls == []


async def test_the_phone_gets_no_folder_or_permission_and_the_desktop_loses_nothing(phone, daemon):
    daemon.answer("/agent/status", {**AGENT_STATUS, "last_error": "it broke: boom"})
    status, listing = await get(phone, "/api/rooms")
    desktop = await read_listing(phone.console.services.rooms)
    # The phone reads its own list, with no direct messages: it may not ask for them.
    assert status == 200 and listing == {**desktop, "dmsBuilt": False}
    assert desktop["unchecked"] == [] and all(not row["unchecked"] for row in desktop["rooms"])

    status, room = await get(phone, f"{DETAIL}?parts=members,agent")
    assert status == 200 and room["members"]["ok"] and room["agent"]["ok"]
    assert room["head"]["unchecked"] == [] and room["head"]["folder"] is None
    assert not any(room["head"]["you"]["canAct"].values())
    assert "boom" not in room["agent"]["data"]["lastError"]


@pytest.mark.parametrize("order", [("phone", "pc"), ("pc", "phone")])
async def test_neither_door_is_handed_the_others_list(phone, daemon, order):
    daemon.answer("/dm/list", {"dms": [dm_listed(files_folder=PRIVATE)], "requests": [DM_REQUEST]})
    await phone.console.services.rooms.ui.update(last_room=DM_ROOM)
    listings = {}
    for door in order:  # both within one hold
        if door == "phone":
            listings[door] = (await get(phone, "/api/rooms"))[1]
        else:
            headers = phone.console.page_headers()
            reply = await phone.console.client.get("/api/rooms", headers=headers)
            listings[door] = await reply.json()
    pc, mine = listings["pc"], listings["phone"]
    assert pc["dmsBuilt"] and pc["dms"][0]["filesFolder"] == PRIVATE and pc["dmRequests"]
    assert (mine["dms"], mine["dmRequests"], mine["lastRoom"]) == ([], [], None)
    assert pc["lastRoom"] == DM_ROOM

    # A change forgets both, so the phone never keeps the list from before it.
    phone.console.services.rooms.changed(None, "list")
    before = len(daemon.bodies("/join/invites"))
    await get(phone, "/api/rooms")
    assert len(daemon.bodies("/join/invites")) == before + 1


def test_a_direct_messages_path_is_blanked_for_the_phone():
    assert trimmed({"dms": [{"filesFolder": PRIVATE}]}) == {"dms": [{"filesFolder": None}]}


async def test_a_failed_part_shows_no_daemon_words_or_command(phone, daemon):
    daemon.refuse("/agent/status", UNKNOWN)
    status, room = await get(phone, f"{DETAIL}?parts=agent")
    assert status == 200
    assert room["agent"] == {
        "ok": False,
        "error": "Couldn't read this (the details are on the PC).",
        "code": "refused",
    }


@pytest.mark.parametrize(
    ("words", "code", "shown"),
    [
        (UNKNOWN, None, "The rooms daemon refused that (the details are on the PC)."),
        # A known code with no words of its own keeps the daemon's: still not shown.
        (UNKNOWN, "not_ready", "The rooms daemon refused that (the details are on the PC)."),
        ("you can't post in this room now", None, "you can't post in this room now"),
    ],
)
async def test_a_refusal_shows_only_words_the_console_knows(phone, daemon, words, code, shown):
    daemon.refuse("/chat/send", words, code)
    status, body = await post(phone, CHAT, {"text": "hi"})
    assert (status, body) == (409, {"error": shown, "code": code or "refused"})


async def test_a_lost_reply_still_reads_as_unsure(phone, daemon):
    daemon.drop("/chat/send")
    status, body = await post(phone, CHAT, {"text": "hi"})
    assert status == 502 and body["code"] in ("daemon_error", "daemon_timeout")
    assert body.keys() == {"error", "code"}
    assert len(daemon.bodies("/chat/send")) == 1  # never retried


async def test_the_21st_message_in_a_minute_counts_mains_and_is_not_sent(phone, daemon):
    for _ in range(10):
        assert (await post(phone, "/api/send", {"text": "to main"}))[0] == 202
    assert (await post(phone, CHAT, {"text": ""}))[0] == 400  # refused, so not counted
    for _ in range(10):
        assert (await post(phone, CHAT, {"text": "hi"}))[0] == 200

    status, body = await post(phone, CHAT, {"text": "one too many"})

    assert (status, body["code"]) == (429, "busy")
    assert len(daemon.bodies("/chat/send")) == 10
