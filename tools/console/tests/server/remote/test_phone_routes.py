"""What a signed-in phone can do: voice, a trimmed snapshot, marked sends, full auto, lockout."""

import asyncio
import json

import pytest

from signal_console.appearance import start_phone_appearance

HIDDEN = {
    "openCommand": "uv run --project C:\\secret\\path console open",
    "models": {"x": 1},
    "appearance": {},
}


@pytest.mark.parametrize(
    ("action", "status", "call"),
    [
        ("voice.start", 202, ("hub", "start")),
        ("voice.stop", 202, ("hub", "stop")),
        ("board.load", 403, None),
        ("board.realign", 403, None),
        ("board.todo", 403, None),
        ("board.stop", 403, None),
        ("sleep.on", 403, None),
        ("sleep.off", 403, None),
        (["voice.start"], 403, None),
    ],
)
async def test_only_voice_actions_run_from_the_phone(phone, action, status, call):
    token = await phone.sign_in()
    body = {"action": action, "args": {"name": "lecture"}}
    response = await phone.client.post(
        "/api/action", json=body, headers=phone.headers(token=token, is_post=True)
    )
    assert response.status == status
    if call is not None:
        for _ in range(100):  # the action runs in the background
            if phone.console.tools.calls:
                break
            await asyncio.sleep(0.01)
    assert phone.console.tools.calls == ([call] if call else [])


async def _first_state_event(stream) -> dict:
    name = None
    while True:
        line = (await asyncio.wait_for(stream.content.readline(), 2)).decode().rstrip("\n")
        if line.startswith("event: "):
            name = line.removeprefix("event: ")
        elif line.startswith("data: ") and name == "state":
            return json.loads(line.removeprefix("data: "))


async def test_phone_snapshot_hides_local_path_and_models(phone, monkeypatch):
    async def snapshot():
        return {"voice": {"running": False}, **HIDDEN}

    monkeypatch.setattr(phone.console.status, "snapshot", snapshot)
    headers = phone.headers(token=await phone.sign_in())

    state = await (await phone.client.get("/api/state", headers=headers)).json()
    async with phone.client.get("/api/events", headers=headers) as stream:
        streamed = await _first_state_event(stream)
        # A live `state` event is trimmed too, not only the first one.
        phone.console.services.events.publish("state", {"live": True, **HIDDEN})
        live = await _first_state_event(stream)

    assert state == streamed == {"voice": {"running": False}}
    assert live == {"live": True}


@pytest.mark.parametrize(
    ("name", "is_sent"),
    [
        ("room.chat", True),
        ("room.agent", True),
        ("room.typing", True),
        ("room.receipt", True),
        ("room.presence", True),
        ("room.working", True),
        ("room.changed", True),
        ("room.unread", True),
        ("room.notice", False),
        ("room.something_new", False),
    ],
)
async def test_phone_stream_carries_only_the_listed_room_events(phone, name, is_sent):
    headers = phone.headers(token=await phone.sign_in())
    data = {"id": "1", "folder": "C:\\secret", "you": {"canAct": {"vote": True}}}
    async with phone.client.get("/api/events", headers=headers) as stream:
        await _first_state_event(stream)
        phone.console.services.events.publish(name, data)
        phone.console.services.events.publish("note", {"id": "2", "text": "after"})
        seen = ""
        while '"after"' not in seen:
            seen += (await asyncio.wait_for(stream.content.readline(), 2)).decode()

    assert (f"event: {name}\n" in seen) == is_sent
    assert "secret" not in seen and "true" not in seen


async def test_phone_send_carries_the_phone_marker(phone):
    queue = phone.console.services.events.subscribe()
    response = await phone.client.post(
        "/api/send",
        json={"text": "status?"},
        headers=phone.headers(token=await phone.sign_in(), is_post=True),
    )
    assert response.status == 202
    name, message = await asyncio.wait_for(queue.get(), 2)
    while (await asyncio.wait_for(queue.get(), 2))[0] != "delivery":
        pass

    assert (name, message["via"], message["text"]) == ("message", "phone", "status?")
    assert [args["prompt"] for op, args in phone.console.daemon.requests if op == "send"] == [
        "[Signal console, phone] the owner: status?"
    ]


@pytest.mark.parametrize("path", ["/api/agent/owner-start", "/api/agent/owner-start/result"])
@pytest.mark.parametrize(
    "body",
    [
        json.dumps({"request": "a" * 32, "repo": "C:\\repos\\app", "prompt": "hi"}),
        "",
        "{not json",
    ],
    ids=["good", "empty", "broken"],
)
async def test_phone_can_never_start_an_unmarked_manager(phone, path, body):
    headers = phone.headers(token=await phone.sign_in(), is_post=True)
    response = await phone.client.post(path, data=body, headers=headers)

    words = (
        "You can only start this kind of manager at the PC, because you have to click Allow there."
    )
    assert (response.status, await response.json()) == (403, {"error": words})
    assert phone.console.daemon.requests == []
    assert phone.console.daemon.spawns == 0  # not even started


async def test_phone_session_sets_full_auto(phone):
    # The phone page shows the same warning before this; the guard table covers no session.
    queue = phone.console.services.events.subscribe()
    response = await phone.client.post(
        "/api/full-auto",
        json={"on": True},
        headers=phone.headers(token=await phone.sign_in(), is_post=True),
    )
    assert (response.status, await response.json()) == (200, {"on": True})
    assert ("set_full_auto", {"on": True}) in phone.console.daemon.requests
    assert await asyncio.wait_for(queue.get(), 2) == ("full_auto", {"on": True})
    name, note = await asyncio.wait_for(queue.get(), 2)
    assert (name, note["text"]) == ("note", "Full auto turned on from the phone.")


async def test_bad_keys_lock_login_and_pairing_for_ten_minutes(phone):
    post = phone.headers(is_post=True)
    for _ in range(5):
        bad = await phone.client.post("/api/login", json={"key": "wrong"}, headers=post)
        assert bad.status == 401
    good_key = phone.access.sessions.issue_login_key(ttl_s=3600)

    locked = await phone.client.post("/api/login", json={"key": good_key}, headers=post)
    pairing = await phone.client.post("/api/remote/pair", json={"key": "x"}, headers=post)
    assert (locked.status, pairing.status) == (429, 429)

    phone.now[0] += 10 * 60 + 1
    unlocked = await phone.client.post("/api/login", json={"key": good_key}, headers=post)
    assert unlocked.status == 200


async def test_phone_and_pc_keep_their_own_looks(phone):
    path = "/api/settings/appearance"
    pc, pc_headers = phone.console.client, phone.console.page_headers()
    token = await phone.sign_in()
    await pc.post(path, json={"theme": "paper"}, headers=pc_headers)
    start_phone_appearance(phone.console.services.appearance_path)

    async def looks():
        on_pc = await (await pc.get(path, headers=pc_headers)).json()
        on_phone = await phone.client.get(path, headers=phone.headers(token=token))
        return on_pc["theme"], (await on_phone.json())["theme"]

    assert await looks() == ("paper", "paper")  # the phone starts with the PC's
    await pc.post(path, json={"theme": "nord"}, headers=pc_headers)
    start_phone_appearance(phone.console.services.appearance_path)  # the door opens again
    assert await looks() == ("nord", "paper")
    headers = phone.headers(token=token, is_post=True)
    await phone.client.post(path, json={"theme": "midnight"}, headers=headers)
    assert await looks() == ("nord", "midnight")


async def test_phone_can_never_start_a_private_job(phone):
    headers = phone.headers(token=await phone.sign_in(), is_post=True)
    path = "/api/agent/private-start"
    response = await phone.client.post(path, json={"prompt": "hi"}, headers=headers)

    words = "You can only start a private job at the PC."
    assert (response.status, await response.json()) == (403, {"error": words})
    assert phone.console.daemon.requests == []
