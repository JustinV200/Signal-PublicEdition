"""Cursors, paging and unread counts."""

import json

from signal_rooms.events.feed import MAX_PAGE_BYTES
from signal_rooms.events.model import Found

MENTION = {"hash": "h", "thread": "agent", "text": "hi"}


def add(room, key: str, kind: str = "kick", data: dict | None = None) -> None:
    room.feed.add(room.log.room, [Found(key, kind, room.other.pub, room.now, data or {})])


def test_pages_return_each_event_once(event_room):
    start = event_room.feed.page(None, 50)["cursor"]
    for number in range(5):
        add(event_room, f"k{number}")
    seen, cursor, more = [], start, True
    while more:
        page = event_room.feed.page(cursor, 2)
        seen += [event["id"] for event in page["events"]]
        cursor, more = page["cursor"], page["more"]
    assert len(seen) == len(set(seen)) == 5
    assert event_room.feed.page(cursor, 2)["events"] == []

    # Large events end a page early instead, and none is skipped or sent twice.
    for number in range(12):
        add(event_room, f"big{number}", "overlap", {"text": "\U0001f600" * 4000})
    seen, more = [], True
    while more:
        page = event_room.feed.page(cursor, 50)
        assert len(json.dumps(page).encode()) <= MAX_PAGE_BYTES and page["events"]
        seen += [event["id"] for event in page["events"]]
        cursor, more = page["cursor"], page["more"]
    assert len(seen) == len(set(seen)) == 12


def test_a_filtered_poll_with_no_match_moves_to_the_head(event_room):
    start = event_room.feed.page(None, 50)["cursor"]
    add(event_room, "k")
    page = event_room.feed.page(start, 50, kinds=["overlap"])
    assert page["events"] == [] and page["cursor"] == event_room.feed.page(None, 1)["cursor"]


def test_unread_counts_and_mark_read_per_thread(event_room):
    add(event_room, "m", "message", {"hash": "h", "thread": "chat", "text": "hi"})
    add(event_room, "n", "mention", MENTION)
    add(event_room, "k")
    event_room.feed.add(
        event_room.log.room, [Found("own", "file_shared", event_room.me.pub, 1, {})]
    )
    room = event_room.log.room
    assert event_room.feed.unread()[room] == {"chat": 1, "agent": 1, "mentions": 1, "events": 1}
    head = event_room.feed.page(None, 1)["cursor"]
    event_room.feed.mark_read(room, "agent", head)
    assert event_room.feed.unread()[room] == {"chat": 1, "agent": 0, "mentions": 0, "events": 1}
