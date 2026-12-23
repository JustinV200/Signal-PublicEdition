"""Rooms on the phone door: every rooms route's answer, and what its service can't do."""

from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from fakes.fake_rooms_daemon import FakeRoomsDaemon
from fakes.rooms_samples import ROOM, TS, standard_room

from signal_console.rooms.errors import RoomsError
from signal_console.rooms.power.paths import PATHS, Kind
from signal_console.server.routes import route_specs
from signal_console.server.services import SERVICES_KEY

from .rooms_table import ON_PHONE, ROOMS_ON_PHONE

SEEN = "c3" * 32
PHONE_WRITES = {"/chat/send", "/presence/read", "/events/read"}
# What to send each of the six; any other route gets `{"text": "hi"}`.
REQUESTS = {
    ("GET", "/api/rooms/{room}"): ("?parts=members,agent", None),
    ("POST", "/api/rooms/{room}/watch"): ("", {}),
    ("POST", "/api/rooms/{room}/read"): ("", {"thread": "chat", "hash": SEEN}),
}
ROOMS_ROUTES = sorted(s.route for s in route_specs() if s.path.startswith("/api/rooms"))


@pytest_asyncio.fixture
async def daemon(phone) -> AsyncIterator[FakeRoomsDaemon]:
    """A fake rooms daemon with one room, behind the phone door's console."""
    fake = FakeRoomsDaemon(phone.console.state_dir / "rooms-daemon")
    standard_room(fake)
    fake.answer("/chat/send", {"hash": "d4" * 32, "ts": TS})
    fake.answer("/presence/read", {})
    fake.answer("/events/read", {})
    await fake.start()
    yield fake
    await fake.stop()


@pytest.fixture
def dialogs(phone) -> list[str]:
    """The titles of the dialogs the desktop's gate was asked for (each refused)."""
    opened: list[str] = []

    async def confirm(title: str, message: str) -> bool:
        opened.append(title)
        return False

    phone.console.services.rooms.gate.confirm = confirm
    return opened


def test_the_table_has_exactly_the_registered_rooms_routes():
    assert sorted(ROOMS_ON_PHONE) == ROOMS_ROUTES


@pytest.mark.parametrize(("method", "path"), ROOMS_ROUTES)
async def test_each_rooms_route_on_the_phone_door(phone, daemon, dialogs, method, path):
    expected = ROOMS_ON_PHONE[(method, path)]  # no row: a new route, decide and add one
    query, body = REQUESTS.get((method, path), ("", {"text": "hi"}))
    headers = phone.headers(token=await phone.sign_in(), is_post=method == "POST")

    response = await phone.client.request(
        method, path.replace("{room}", ROOM) + query, headers=headers, json=body
    )

    assert response.status == expected, await response.text()
    written = {called for called, _ in daemon.calls if PATHS[called] is not Kind.READ}
    assert written <= PHONE_WRITES
    assert dialogs == []
    if expected != ON_PHONE:
        assert daemon.calls == []


async def test_the_phone_app_cannot_sign_or_raise_a_dialog(phone, daemon, dialogs):
    rooms = phone.client.server.app[SERVICES_KEY].rooms

    for send in (
        lambda: rooms.client.write("/admin/kick", {"room": ROOM}),
        lambda: rooms.client.write("/agent/ask", {"room": ROOM, "text": "hi"}),
        lambda: rooms.client.remove_picks(ROOM, ["Read"]),
        lambda: rooms.gate.ask_then_write("/admin/kick", None),
    ):
        with pytest.raises(RoomsError):
            await send()
    assert (daemon.calls, dialogs) == ([], [])
