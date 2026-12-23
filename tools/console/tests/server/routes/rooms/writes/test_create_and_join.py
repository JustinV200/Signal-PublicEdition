"""Making a room: the email is saved first, and the recovery code is only in the reply."""

import json

import pytest

ROOM = "ab" * 32
BODY = {"name": "Lab", "mode": "secure", "email": "me@example.com", "emailConsent": True}
MADE = {"room": ROOM, "name": "Lab", "folder": "C:\\rooms\\Lab", "mode": "secure"}


async def test_an_email_that_cant_be_saved_sends_nothing(rooms_page, rooms_daemon, monkeypatch):
    async def broken(**changes):
        raise OSError("C:\\secret\\rooms-ui.json")

    monkeypatch.setattr(rooms_page.console.services.rooms.ui, "update", broken)
    reply = await rooms_page.post("/api/rooms/create", BODY)
    got = await reply.json()
    assert (reply.status, got["error"]) == (502, "Couldn't save that on this PC. Nothing was sent.")
    assert got["code"] == "refused"  # an uncertain code would hide those words
    assert rooms_daemon.calls == []


@pytest.mark.parametrize(
    ("extra", "code", "key"),
    [
        ({"recovery_code": "SECRET-CODE", "recovery_key": "k1"}, "SECRET-CODE", "k1"),
        ({"recovery_code": "SECRET-CODE"}, "SECRET-CODE", None),
        ({}, None, None),  # the room exists all the same
    ],
)
async def test_create_answers_with_what_the_daemon_gave(rooms_page, rooms_daemon, extra, code, key):
    rooms_daemon.answer("/join/create", {**MADE, **extra})
    got = await (await rooms_page.post("/api/rooms/create", BODY)).json()
    assert (got["ok"], got["room"], got["recoveryCode"], got["recoveryKey"]) == (
        True,
        ROOM,
        code,
        key,
    )
    assert (await rooms_page.console.services.rooms.ui.read()).email == BODY["email"]
    assert rooms_daemon.bodies("/join/create") == [{"name": "Lab", "mode": "secure"}]
    assert rooms_page.activity()[0]["text"] == 'Made a room. Room: "Lab"'
    assert "SECRET" not in json.dumps([rooms_page.activity(), rooms_page.events()])


async def test_a_vote_row_starts_with_our_words(rooms_page, rooms_daemon):
    entry = {"id": ROOM, "name": "Voted yes", "folder": None, "status": "member"}
    rooms_daemon.answer("/rooms/list", {"rooms": [entry]})
    rooms_daemon.answer("/join/vote", {"entry": ROOM})
    await rooms_page.post(f"/api/rooms/{ROOM}/vote", {"request": ROOM, "choice": "deny"})
    assert rooms_page.activity()[0]["text"] == 'Voted on a join request. Room: "Voted yes"'
