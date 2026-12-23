"""The /events routes: the list, unread and read replies."""

from types import SimpleNamespace

import pytest

from signal_rooms.chat.labels import short_fingerprint
from signal_rooms.daemon.api.routes.events import ROUTES
from signal_rooms.daemon.service import ServiceError
from signal_rooms.store import update_room
from signal_rooms.sync import ROOM_NOT_READY

BY_PATH = {route.path: route for route in ROUTES}


def _pending(room) -> None:
    update_room(room.state, room.log.room, status="pending")


def _unreadable_index(room) -> None:
    (room.state / "rooms.json").write_text("not json", encoding="utf-8")


def _not_loaded(room) -> None:
    room.context.components["sync"] = SimpleNamespace(rooms=SimpleNamespace(get=lambda _: None))


def _kicked(room) -> None:  # the index still says "member"
    room.log.kick(room.other, room.me)
    room.sync_log()


def _ended(room) -> None:  # the index still says "member"
    room.log.end()
    room.sync_log()


@pytest.mark.parametrize(
    ("event_room", "change", "in_room"),
    [
        (True, _pending, None),
        (True, _unreadable_index, None),
        (True, _not_loaded, None),
        (False, _kicked, False),
        (True, _ended, False),
    ],
    ids=["pending", "unreadable-index", "not-loaded", "kicked", "ended"],
    indirect=["event_room"],
)
def test_in_room_by_room_state(event_room, change, in_room):
    """None: the daemon can't tell, so a request naming the room fails."""

    def listed(body: dict) -> dict:
        return BY_PATH["/events/list"].handler(event_room.context, body)

    change(event_room)
    named = {"room": event_room.log.room}
    if in_room is None:
        with pytest.raises(ServiceError, match=ROOM_NOT_READY):
            listed(named)
    else:
        assert listed(named)["in_room"] is in_room
    assert "in_room" not in listed({})  # naming no room still answers


def test_list_unread_and_read(event_room):
    def call(path: str, body: dict) -> dict:
        return BY_PATH[path].handler(event_room.context, body)

    event_room.collect()
    event_room.say(event_room.other, "hello")
    event_room.collect()
    listed = call("/events/list", {"kinds": ["message"], "limit": 5})
    assert listed["events"][0]["data"]["text"] == "hello"
    room = event_room.log.room
    assert call("/events/unread", {})["rooms"][room]["chat"] == 1
    call("/events/read", {"room": room, "thread": "chat", "cursor": listed["cursor"]})
    assert call("/events/unread", {})["rooms"] == {}
    with pytest.raises(ServiceError):
        call("/events/list", {"kinds": ["bogus"]})

    # in_room comes only with a named room, and False only when we know we're not in it.
    assert listed["events"][0]["who_key"] == short_fingerprint(event_room.other.pub)
    assert "in_room" not in listed
    assert call("/events/list", {"room": room})["in_room"] is True
    assert call("/events/list", {"room": "f" * 64})["in_room"] is False
    components = event_room.context.components
    sync = components.pop("sync")
    with pytest.raises(ServiceError, match=ROOM_NOT_READY):  # can't tell: not "you left"
        call("/events/list", {"room": room})
    components["sync"] = sync
    update_room(event_room.state, room, status="removed")
    left = call("/events/list", {"room": room})
    assert left["in_room"] is False and left["events"]
