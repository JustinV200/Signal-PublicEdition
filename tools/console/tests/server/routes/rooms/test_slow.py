"""Slow and shared reads: what a hung route may cost the others, in time and in fields.

That each unknown field is named is test_checked.py's."""

import asyncio
import json

import pytest
from fakes.rooms_samples import JOIN_REQUESTS, ROOM, ROOMS_LIST, standard_room, sync_status

from signal_console.rooms.daemon import client as client_module
from signal_console.rooms.daemon import reply
from signal_console.rooms.reads import RoomReads, read_advanced, read_listing
from signal_console.rooms.reads.calls import ExtraLimits

IDS = [ROOM] + [f"{n:064x}" for n in range(1, 10)]  # more rooms than the 8 read slots
OTHER = IDS[1]
ONE = f"/api/rooms/{ROOM}"


def many_rooms(daemon, ids=IDS):
    standard_room(daemon)
    member = {**ROOMS_LIST["rooms"][0], "last_activity": None}
    daemon.answer("/rooms/list", {"rooms": [{**member, "id": room} for room in ids]})
    status = sync_status()
    row = status["rooms"][0]
    daemon.answer("/sync/status", {**status, "rooms": [{**row, "room": room} for room in ids]})


async def fresh_listing(console, page):
    console.services.rooms.listing_hold.drop()
    return await (await page.get("/api/rooms")).json()


def changes(before, after):
    return {key: after[key] for key in after if after[key] != before[key]}


async def test_a_hang_in_one_room_costs_only_that_room(
    console, rooms_daemon, rooms_page, scaled, monkeypatch
):
    many_rooms(rooms_daemon)
    send = client_module.post_once

    async def post_once(session, record, path, data):
        if path == "/agent/access" and json.loads(data)["room"] == ROOM:
            await asyncio.sleep(60)
        return await send(session, record, path, data)

    monkeypatch.setattr(client_module, "post_once", post_once)
    body = await fresh_listing(console, rooms_page)
    assert {row["id"]: row["fullAuto"] for row in body["rooms"]} == {
        **dict.fromkeys(IDS, False),
        ROOM: None,
    }


@pytest.mark.parametrize(
    ("mine", "other", "total"),
    [
        (JOIN_REQUESTS, {}, 1),
        ({"requests": []}, {}, None),
        ({"requests": []}, {"requests": []}, 0),
    ],
)
async def test_the_overall_to_vote_is_never_a_false_zero(
    console, rooms_daemon, rooms_page, mine, other, total
):
    many_rooms(rooms_daemon, [ROOM, OTHER])
    rooms_daemon.answer("/join/requests", lambda body: mine if body["room"] == ROOM else other)
    assert (await fresh_listing(console, rooms_page))["toVote"] == total


async def test_a_failed_head_stops_the_parts_reads(rooms_daemon, rooms_page):
    standard_room(rooms_daemon)
    rooms_daemon.refuse("/admin/view", "no such room")
    for path in ("/skills/list", "/report/list", "/join/codes", "/admin/log", "/files/list"):
        rooms_daemon.hold(path)
    for path in ("/agent/status", "/agent/access", "/code/repos/list"):
        rooms_daemon.hold(path)
    parts = "codes,history,files,agent,skills,reports,code"
    assert (await rooms_page.get(f"{ONE}?parts={parts}")).status == 404
    async with asyncio.timeout(2):  # all 8 slots would be taken for 10 s
        assert (await rooms_page.get("/api/rooms/tools")).status == 200


async def test_one_reader_giving_up_leaves_a_shared_call(console, rooms_daemon, rooms_page, scaled):
    standard_room(rooms_daemon)
    held = rooms_daemon.hold("/presence/view")
    reads = RoomReads(console.services.rooms.client, ROOM)
    patient = asyncio.create_task(reads.maybe("/presence/view"))
    limited = asyncio.create_task(reads.limited(ExtraLimits()).maybe("/presence/view"))
    assert not (await limited).is_known
    held.set()
    assert (await patient).value["members"]
    assert len(rooms_daemon.bodies("/presence/view")) == 1


async def test_a_cancelled_listing_caller_leaves_the_other_its_list(
    console, rooms_daemon, rooms_page
):
    standard_room(rooms_daemon)
    held = rooms_daemon.hold("/presence/view")
    first = asyncio.create_task(read_listing(console.services.rooms))
    await asyncio.sleep(0.1)
    second = asyncio.create_task(read_listing(console.services.rooms))
    await asyncio.sleep(0.05)
    first.cancel()
    await asyncio.sleep(0.05)
    held.set()
    assert (await asyncio.wait_for(second, 5))["rooms"][0]["online"] == 2


async def forty_rooms(service, daemon):
    """The rows of forty rooms while nothing is wrong, by id."""
    many_rooms(daemon, [ROOM] + [f"{n:064x}" for n in range(1, 40)])
    good = {row["id"]: row for row in (await read_listing(service))["rooms"]}
    service.listing_hold.drop()
    return good


def lost_fields(good, body):
    """Per row, the fields that changed; each has to be named as unchecked."""
    lost = [set(changes(good[row["id"]], row)) - {"unchecked"} for row in body["rooms"]]
    assert lost == [set(row["unchecked"]) for row in body["rooms"]]
    return lost


# Each part of the rule matters here: the cap of 3 in flight, the stop after 3 timeouts
# (the time limit below) and counting an extra's time from when it gets its read slot.
@pytest.mark.parametrize(
    ("held", "lost"),
    [
        (["/presence/view"], {"online"}),
        (["/presence/view", "/agent/access", "/join/requests"], {"online", "fullAuto", "toVote"}),
    ],
)
async def test_forty_rooms_lose_only_the_hung_fields(console, rooms_daemon, busy, held, lost):
    service = console.services.rooms
    good = await forty_rooms(service, rooms_daemon)
    busy.update(held)
    started = asyncio.get_running_loop().time()
    body = await read_listing(service)
    took = asyncio.get_running_loop().time() - started
    assert lost_fields(good, body) == [lost] * 40
    if len(held) == 1:
        assert took < 9  # about 8.3 s; the backstop for all of them is 10


async def test_advanced_beside_the_list_takes_no_read_slot_from_it(console, rooms_daemon, busy):
    service = console.services.rooms
    good = await forty_rooms(service, rooms_daemon)
    busy.add("/presence/view")
    started = asyncio.get_running_loop().time()
    body, advanced = await asyncio.gather(read_listing(service), read_advanced(service))
    assert lost_fields(good, body) == [{"online"}] * 40
    assert advanced["keyFull"]
    assert asyncio.get_running_loop().time() - started < 9


@pytest.mark.parametrize(
    ("held", "path", "body"),
    [
        ("/presence/view", "thread", None),
        ("/admin/view", "skill?name=triage", None),
        ("/admin/view", "preview", {"op": "kick", "fields": {}}),
    ],
)
async def test_a_hung_extra_doesnt_hold_up_a_single_read(
    rooms_daemon, rooms_page, scaled, monkeypatch, held, path, body
):
    monkeypatch.setattr(reply, "timeout_for", lambda path: 30.0)
    standard_room(rooms_daemon)
    rooms_daemon.hold(held)
    url = f"{ONE}/{path}"
    async with asyncio.timeout(5):
        sent = await (rooms_page.get(url) if body is None else rooms_page.post(url, body))
    assert sent.status == 200, await sent.text()


async def test_a_hung_room_list_doesnt_hold_up_advanced(console, rooms_daemon, scaled, monkeypatch):
    monkeypatch.setattr(reply, "timeout_for", lambda path: 30.0)
    standard_room(rooms_daemon)
    rooms_daemon.hold("/rooms/list")
    async with asyncio.timeout(5):
        advanced = await read_advanced(console.services.rooms)
    assert advanced["keyFull"] and advanced["roomsFolder"] is None
