"""The waiting recovery code and "I saved it": the page's replies, and where the code never goes."""

import logging

import pytest

ROOM, KEY = "ab" * 32, "cd" * 32
HERE = f"/api/rooms/{ROOM}"
CODE_PATH, SAVED_PATH = "/admin/recovery/code", "/admin/recovery/saved"
SECRET = "SECRET-CODE"


@pytest.mark.parametrize(
    ("answered", "status", "code", "key"),
    [
        ({"code": SECRET, "key": KEY}, 200, SECRET, KEY),
        ({"code": None, "key": None}, 200, None, None),
        # Today's daemon deletes as it answers, so a code is handed on without a key.
        ({"code": SECRET}, 200, SECRET, None),
        ({"code": SECRET, "key": "odd"}, 200, SECRET, None),
        # None of these may read as "no code is waiting".
        ({}, 409, None, None),
        ({"code": ""}, 409, None, None),
        ({"code": [SECRET]}, 409, None, None),
    ],
)
async def test_reading_the_code(rooms_page, rooms_daemon, caplog, answered, status, code, key):
    caplog.set_level(logging.DEBUG)
    rooms_daemon.answer(CODE_PATH, answered)
    reply = await rooms_page.post(f"{HERE}/recovery-code", {})
    got = await reply.json()
    assert reply.status == status, got
    if status == 200:
        assert (got["recoveryCode"], got["recoveryKey"]) == (code, key)
    else:
        assert SECRET not in str(got)
    assert rooms_daemon.bodies(CODE_PATH) == [{"room": ROOM}]
    assert rooms_page.activity() == [] and rooms_page.events() == []
    assert SECRET not in caplog.text


@pytest.mark.parametrize(("answered", "saved"), [({}, True), ({"saved": False}, False)])
async def test_saying_it_is_saved_sends_the_key_given(rooms_page, rooms_daemon, answered, saved):
    rooms_daemon.answer(SAVED_PATH, answered)
    reply = await rooms_page.post(f"{HERE}/recovery-saved", {"key": KEY})
    assert (await reply.json()) == {"ok": True, "saved": saved}
    assert rooms_daemon.bodies(SAVED_PATH) == [{"room": ROOM, "key": KEY}]
    assert [data["parts"] for _, data in rooms_page.events()] == [["head"]]
    assert rooms_page.activity() == []


async def test_a_bad_key_and_a_failed_read_send_nothing_more(rooms_page, rooms_daemon):
    for body in ({}, {"key": "k1"}, {"key": None}, {"key": KEY, "code": SECRET}):
        reply = await rooms_page.post(f"{HERE}/recovery-saved", body)
        assert reply.status == 400, body
    assert rooms_daemon.calls == []
    rooms_daemon.fail(CODE_PATH, 500)
    reply = await rooms_page.post(f"{HERE}/recovery-code", {})
    got = await reply.json()
    assert (reply.status, got["code"]) == (409, "busy")
    assert "sent" not in got["error"]
