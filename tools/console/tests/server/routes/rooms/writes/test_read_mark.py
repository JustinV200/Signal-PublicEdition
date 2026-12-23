"""The read mark never covers a message that hasn't been on screen."""

import pytest

ROOM = "ab" * 32
ROUTE = f"/api/rooms/{ROOM}/read"
OLD, SEEN, NEW, LATE, OTHER = ("1" * 64, "2" * 64, "3" * 64, "4" * 64, "5" * 64)
# The thread, top to bottom: LATE arrived late but sorts above SEEN; NEW is below it.
THREAD = [OLD, LATE, SEEN, NEW]


def _event(number: int, message: str, thread: str = "chat") -> dict:
    data = {"hash": message, "thread": thread, "text": "t", "truncated": False}
    return {"id": f"feed-{number}", "kind": "message", "who": ROOM, "data": data}


@pytest.mark.parametrize(
    ("feed", "page", "marked"),
    [
        ([SEEN, NEW], THREAD, "feed-0"),  # newer unseen: stays unread
        ([SEEN, LATE], THREAD, "feed-1"),  # a late one above is covered
        ([SEEN, LATE, NEW], THREAD, "feed-1"),
        ([SEEN, NEW, LATE], THREAD, "feed-0"),
        ([OLD, NEW, SEEN], THREAD, "feed-0"),  # an unseen one arrived first: stop before it
        ([NEW, SEEN], THREAD, None),
        ([SEEN, LATE], None, "feed-0"),  # the thread can't be read: the shown one only
        ([OLD, NEW], THREAD, None),  # no event for the shown message
    ],
)
async def test_how_far_the_mark_goes(rooms_page, rooms_daemon, feed, page, marked):
    events = [_event(number, message) for number, message in enumerate(feed)]
    events.insert(1, _event(9, OTHER, "agent"))  # the other thread is skipped over
    rooms_daemon.answer("/presence/read", {"moved": True})
    rooms_daemon.answer("/events/list", {"events": events, "more": False, "cursor": "feed-99"})
    rooms_daemon.answer("/events/read", {})
    if page:
        messages = [{"hash": message} for message in page]
        rooms_daemon.answer("/chat/list", {"messages": messages, "next": None, "skipped": 0})
    reply = await rooms_page.post(ROUTE, {"thread": "chat", "hash": SEEN})
    assert reply.status == 200
    expected = [{"room": ROOM, "thread": "chat", "cursor": marked}] if marked else []
    assert rooms_daemon.bodies("/events/read") == expected
    assert rooms_daemon.bodies("/presence/read") == [{"room": ROOM, "thread": "chat", "hash": SEEN}]
