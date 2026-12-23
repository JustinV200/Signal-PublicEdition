"""The other reads: bad requests, the fixed paths, the thread, summary, preview and watch."""

import pytest
from fakes.rooms_samples import ASK, REPLY, ROOM, SAM_KEY, standard_room

ONE = f"/api/rooms/{ROOM}"


@pytest.mark.parametrize(
    ("path", "body", "status", "code"),
    [
        ("/api/rooms/abc", None, 404, "no_room"),
        (f"{ONE}?parts=wallet", None, 400, "bad_request"),
        (f"{ONE}?parts=", None, 400, "bad_request"),
        (f"{ONE}/thread?limit=0", None, 400, "bad_request"),
        (f"{ONE}/thread?limit=+5", None, 400, "bad_request"),
        (f"{ONE}/thread?thread=x", None, 400, "bad_request"),
        (f"{ONE}/thread?before={'1' * 101}", None, 400, "bad_request"),
        (f"{ONE}/summary?for=x", None, 400, "bad_request"),
        (f"{ONE}/skill", None, 400, "bad_request"),
        ("/api/rooms/people?room=abc", None, 404, "no_room"),
        (f"{ONE}/preview", {"op": "kick", "fields": {"recovery_code": "x"}}, 400, "bad_request"),
        (f"{ONE}/preview", {"op": "Kick!", "fields": {}}, 400, "bad_request"),
        (f"{ONE}/watch", {"room": ROOM}, 400, "bad_request"),
        ("/api/rooms/last-open", {"room": "abc"}, 400, "bad_request"),
        ("/api/rooms/last-open", {}, 400, "bad_request"),
    ],
)
async def test_bad_requests_reach_no_daemon(rooms_daemon, rooms_page, path, body, status, code):
    standard_room(rooms_daemon)
    send = rooms_page.get(path) if body is None else rooms_page.post(path, body)
    reply = await send
    assert (reply.status, (await reply.json())["code"]) == (status, code)
    assert rooms_daemon.calls == []


@pytest.mark.parametrize(
    ("path", "key"),
    [
        ("/api/rooms/settings", "sendTyping"),
        (f"/api/rooms/people?room={ROOM}", "people"),
        ("/api/rooms/tools", "servers"),
        (f"{ONE}/join", "stage"),
        (f"{ONE}/summary?for=join", "ready"),
        (f"{ONE}/skill?name=triage", "files"),
    ],
)
async def test_each_read_reaches_its_own_handler(rooms_daemon, rooms_page, path, key):
    standard_room(rooms_daemon)
    reply = await rooms_page.get(path)
    assert reply.status == 200, await reply.text()
    assert key in await reply.json()


async def test_the_agent_thread_and_the_opt_in_summary(rooms_daemon, rooms_page):
    standard_room(rooms_daemon)
    page = await (await rooms_page.get(f"{ONE}/thread?thread=agent")).json()
    assert [m["hash"] for m in page["messages"]] == [ASK, REPLY]
    asker = page["messages"][1]["asker"]
    assert (asker["key"], asker["name"], asker["keyShort"]) == (SAM_KEY, "Sam Reyes", "5B0D E4A8")
    assert (page["next"], page["skipped"], page["seen"]) == (None, 0, [])
    assert rooms_daemon.bodies("/chat/list") == [{"room": ROOM, "thread": "agent", "limit": 50}]
    summary = await (await rooms_page.get(f"{ONE}/summary?for=opt_in")).json()
    assert summary["ready"] is True
    assert summary["summary"]["name"] == "Website project"


async def test_preview_spells_a_payer_for_the_daemon(rooms_daemon, rooms_page):
    standard_room(rooms_daemon)
    fields = {"key": "payer", "value": {"runsOn": "asker"}}
    reply = await rooms_page.post(f"{ONE}/preview", {"op": "setting", "fields": fields})
    assert reply.status == 200
    assert rooms_daemon.bodies("/admin/preview")[0]["fields"]["value"] == {"runs_on": "asker"}


async def test_watch_leases_the_room_and_last_open_is_listed(console, rooms_daemon, rooms_page):
    standard_room(rooms_daemon)
    assert (await rooms_page.post(f"{ONE}/watch", {})).status == 200
    assert console.services.rooms.leases.active() == (ROOM,)
    assert rooms_daemon.calls == []
    await rooms_page.get("/api/rooms")  # held; last-open must not leave it stale
    await rooms_page.post("/api/rooms/last-open", {"room": ROOM})
    assert (await (await rooms_page.get("/api/rooms")).json())["lastRoom"] == ROOM
