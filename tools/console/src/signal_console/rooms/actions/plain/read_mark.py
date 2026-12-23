"""Marking a thread read up to the newest message of others on screen.

Part of rooms/actions/plain. The unread count comes from the event feed, whose order is the
order things arrived: a message that synced late has a newer event and sorts higher in the
thread. So the mark moves past an event only when its message is at or above the shown one.
"""

from collections.abc import Mapping
from typing import Any

from signal_console.rooms import RoomsError, choice_field, hex_field
from signal_console.rooms.actions.model import Action, Call
from signal_console.rooms.errors import daemon_error, is_dm

THREADS = ("chat", "agent")
PAGE = 200  # the daemon's largest page
MESSAGE_KINDS = ("message", "mention")


async def _thread_events(call: Call, thread: str) -> list[dict[str, Any]]:
    """The newest message events of this thread, oldest first.

    Read with the client, not `RoomReads`: that keeps only the feed's warning events.
    """
    body = {"room": call.room, "kinds": list(MESSAGE_KINDS), "limit": PAGE}
    reply = await call.service.client.read("/events/list", body)
    if not isinstance(reply.get("events"), list):
        raise daemon_error()
    return [
        event
        for event in reply["events"]
        if isinstance(event, dict)
        and isinstance(event.get("data"), dict)
        and event["data"].get("thread") == thread
    ]


async def _thread_places(call: Call, thread: str) -> dict[str, int]:
    """Each message's place in the newest page of the thread; {} when it can't be read."""
    try:
        page = await call.reads().get("/chat/list", thread=thread, limit=PAGE)
    except RoomsError:
        return {}
    return {row["hash"]: at for at, row in enumerate(page["messages"]) if "hash" in row}


def _target(hashes: list[Any], shown: int, places: Mapping[str, int], seen: str) -> int:
    """The last event it is safe to mark, or -1: `shown` is the seen message's event."""
    if seen not in places:
        return shown
    limit = places[seen]
    below = next((at for at, h in enumerate(hashes) if places.get(h, -1) > limit), None)
    if below is not None and below < shown:
        return below - 1  # an unseen message arrived before the shown one: stop short of it
    while shown + 1 < len(hashes) and places.get(hashes[shown + 1], limit + 1) <= limit:
        shown += 1
    return shown


async def _read(call: Call) -> dict[str, Any]:
    thread = choice_field(call.body, "thread", THREADS)
    seen = hex_field(call.body, "hash")
    await call.write("/presence/read", {"room": call.room, "thread": thread, "hash": seen})
    try:
        events = await _thread_events(call, thread)
    except RoomsError as error:
        if is_dm(error):  # a direct message has no events, so nothing to count down
            return {}
        raise
    hashes = [event["data"].get("hash") for event in events]
    if seen not in hashes:  # our own message, or one older than the page: nothing to mark
        return {}
    at = _target(hashes, hashes.index(seen), await _thread_places(call, thread), seen)
    if at >= 0 and isinstance(events[at].get("id"), str):
        # An event's id, never the reply's `cursor`: that can be the head of the whole feed.
        mark = {"room": call.room, "thread": thread, "cursor": events[at]["id"]}
        await call.write("/events/read", mark)
    return {}


ACTION = Action("{room}/read", frozenset({"thread", "hash"}), _read)
