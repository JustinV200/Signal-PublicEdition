"""The rooms daemon client: each way a call fails, the retry rule, and the token staying put."""

import json

import aiohttp
import pytest
import pytest_asyncio
from fakes.fake_rooms_daemon import FakeRoomsDaemon

from signal_console.rooms import RoomsClient, RoomsError
from signal_console.rooms.daemon import client as client_module
from signal_console.rooms.daemon import reply as reply_module


@pytest_asyncio.fixture
async def daemon(tmp_path):
    fake = FakeRoomsDaemon(tmp_path)
    await fake.start()
    yield fake
    await fake.stop()


@pytest_asyncio.fixture
async def client(tmp_path):
    async with aiohttp.ClientSession() as session:
        yield RoomsClient(session, tmp_path)


def _edit_record(daemon, **changes):
    path = daemon.folder / "daemon.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), **changes}))


# Each of these shortens only the limit its row is about, so a slow PC can't trip the other.
def _nothing_listens(daemon, monkeypatch):
    _edit_record(daemon, port=1)
    monkeypatch.setattr(reply_module, "CONNECT_TIMEOUT_S", 0.15)


def _never_answers(daemon, monkeypatch):
    daemon.hold("/x")
    monkeypatch.setattr(reply_module, "DEFAULT_TIMEOUT_S", 0.3)


@pytest.mark.parametrize(
    ("arrange", "status", "code"),
    [
        (lambda d, _: (d.folder / "daemon.json").unlink(), 502, "daemon_down"),
        (lambda d, _: _edit_record(d, port=True), 502, "daemon_down"),
        (lambda d, _: _edit_record(d, console_token="a b"), 502, "daemon_down"),
        (_nothing_listens, 502, "daemon_down"),
        (lambda d, _: None, 501, "not_built"),
        (lambda d, _: d.refuse("/x", "No such room."), 404, "no_room"),
        # A code the daemon sends wins over its words; an unknown one falls back to them.
        (
            lambda d, _: d.refuse("/x", "Reworded.", "needs_recovery_code"),
            409,
            "needs_recovery_code",
        ),
        (lambda d, _: d.refuse("/x", "No such room.", "surprise"), 404, "no_room"),
        (lambda d, _: d.fail("/x", 403), 502, "daemon_error"),
        (lambda d, _: d.fail("/x", 500), 502, "daemon_error"),
        (lambda d, _: d.raw("/x", b"not json"), 502, "daemon_error"),
        (lambda d, _: d.raw("/x", b"[1]"), 502, "daemon_error"),
        (_never_answers, 502, "daemon_timeout"),
    ],
)
async def test_failures_become_errors_without_the_token(
    daemon, client, monkeypatch, caplog, arrange, status, code
):
    arrange(daemon, monkeypatch)
    with pytest.raises(RoomsError) as caught:
        await client.read("/x")
    assert (caught.value.status, caught.value.code) == (status, code)
    assert daemon.token not in f"{caught.value.body()} {caught.value.daemon_words} {caplog.text}"


async def test_a_dropped_read_is_tried_again_and_a_dropped_write_is_not(daemon, client, caplog):
    daemon.answer("/x", {"ok": 1})
    daemon.drop("/x")
    assert await client.read("/x", {"a": 1}) == {"ok": 1}
    daemon.drop("/x")
    with pytest.raises(RoomsError) as caught:
        await client.write("/x", {"a": 2})
    assert caught.value.code == "daemon_error"
    # The write may have happened, so it leaves a trace, without the token or aiohttp's error.
    assert "rooms daemon /x: ServerDisconnectedError" in caplog.text
    assert daemon.token not in caplog.text
    assert caught.value.__context__.__context__ is None
    assert daemon.bodies("/x") == [{"a": 1}, {"a": 1}, {"a": 2}]


async def test_a_restart_is_followed_and_a_missing_route_is_asked_every_time(daemon, client):
    for _ in range(2):
        with pytest.raises(RoomsError, match="Not available yet"):
            await client.read("/new")
    assert len(daemon.bodies("/new")) == 2

    await daemon.stop()  # daemon.json is left behind
    with pytest.raises(RoomsError) as stopped:
        await client.read("/new")
    assert stopped.value.code == "daemon_down"

    await daemon.restart()  # a new port and token
    daemon.answer("/new", {"ok": 1})
    assert await client.read("/new") == {"ok": 1}


async def test_a_route_that_keeps_failing_is_logged_once_per_change(daemon, client, caplog):
    async def fails():
        with pytest.raises(RoomsError):
            await client.read("/x")

    daemon.fail("/x", 500)
    await fails()
    await fails()
    daemon.raw("/x", b"not json")  # a different trouble
    await fails()
    daemon.answer("/x", {})
    await client.read("/x")
    daemon.raw("/x", b"not json")  # the same one, after it worked
    await fails()
    assert caplog.text.count("rooms daemon /x:") == 3


async def test_the_log_line_for_a_failing_route_holds_none_of_the_daemons_words(
    daemon, client, caplog
):
    daemon.fail("/x", 500, r"can't read C:\Users\sam\notes.txt: Priya Raman said no")
    with pytest.raises(RoomsError):
        await client.read("/x")
    assert "rooms daemon /x: daemon_error, HTTP 500" in caplog.text
    assert "notes.txt" not in caplog.text and "Priya" not in caplog.text


async def test_one_failing_room_is_logged_once_while_another_works(
    daemon, client, monkeypatch, caplog
):
    broken = "a1b2c3d4" * 8

    async def post_once(session, record, path, data):
        if json.loads(data)["room"] == broken:
            raise aiohttp.ClientError
        return {}

    monkeypatch.setattr(client_module, "post_once", post_once)
    for _ in range(3):
        with pytest.raises(RoomsError):
            await client.read("/presence/view", {"room": broken})
        await client.read("/presence/view", {"room": "b"})
    said = [r.getMessage() for r in caplog.records if "/presence/view" in r.getMessage()]
    assert len(said) == 1 and "(room a1b2c3d4)" in said[0]


def test_a_preview_and_a_leave_get_longer():
    paths = ("/admin/preview", "/admin/leave", "/admin/view", "/admin/kick", "/agent/ask")
    assert [reply_module.timeout_for(path) for path in paths] == [20.0, 30.0, 10.0, 10.0, 30.0]
