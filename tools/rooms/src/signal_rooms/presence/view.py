"""room_view: one room's presence as the UI shows it (the /presence/view reply).

Part of presence/. UI only. It reads under the room's lock and holds no presence lock while
doing so.
"""

from collections.abc import Callable, Mapping
from typing import Any

from signal_rooms.chat import Message, short_fingerprint
from signal_rooms.membership.join import names_from_log
from signal_rooms.presence.errors import PresenceError
from signal_rooms.presence.receipts import THREADS, further, seen_by, stored_marks
from signal_rooms.presence.service import PresenceService
from signal_rooms.presence.words import seen_text, typing_text

Name = Callable[[str], str]


def room_view(service: PresenceService, room_id: str) -> dict[str, Any]:
    """Members, who is typing, who has read what, and our switches.

    Raises:
        PresenceError: sync or chat isn't running, or there is no such room.
        ChatError: the room isn't in the rooms index, or isn't open yet.
    """
    engine, chat = service.engine(), service.chat()
    if engine is None or chat is None:
        raise PresenceError("sync isn't running")
    room = engine.rooms.get(room_id)
    if room is None:
        raise PresenceError("no such room")
    with room.lock:
        state = room.view.current() if room.view.room_id else None
        keys = sorted(state.members) if state else []
        endpoints = dict(state.endpoints) if state else {}
    names = names_from_log(room)

    def name(key: str) -> str:
        return names.get(key) or short_fingerprint(key)

    members = [_member(service, key, endpoints.get(key), names.get(key)) for key in keys]
    online = {m["key"] for m in members if m["online"] and not m["you"]}
    typing = [k for k in service.typers.typing_in(room_id) if k in online]
    settings = service.settings
    seen: dict[str, list] = {thread: [] for thread in THREADS}
    if settings.receipts:
        stored = stored_marks(engine.content, room_id)
        others = [k for k in keys if k != service.own_key]
        for thread in THREADS:
            messages = chat.thread(room_id, thread).messages
            positions = {}
            for key in others:
                marks = [*service.book.live(room_id, key, thread), *stored.get(key, [])]
                at = further(messages, [m for m in marks if m.thread == thread])
                if at is not None:
                    positions[key] = at
            seen[thread] = _seen_rows(messages, positions, others, name)
    return {
        "members": members,
        "typing": {"keys": typing, "text": typing_text([name(k) for k in typing])},
        "seen": seen,
        "settings": {"typing": settings.typing, "receipts": settings.receipts},
    }


def _member(
    service: PresenceService, key: str, node: str | None, name: str | None
) -> dict[str, Any]:
    you = key == service.own_key
    return {
        "key": key,
        "fingerprint": short_fingerprint(key),
        "name": name,
        "you": you,
        "online": you or (node is not None and service.tracker.is_online(node)),
        "last_seen": None if you or node is None else service.tracker.last_seen(node),
    }


def _seen_rows(
    messages: tuple[Message, ...], positions: Mapping[str, int], others: list[str], name: Name
) -> list[dict[str, Any]]:
    """One row per message somebody's reading stops at, oldest first.

    "Everyone" means every other member but the author has read that far, and there are two or
    more of them (with one, the name says more).
    """
    readers = seen_by(messages, positions)
    rows = []
    for index, message in enumerate(messages):
        if message.hash not in readers:
            continue
        audience = [k for k in others if k != message.author]
        everyone = len(audience) > 1 and all(positions.get(k, -1) >= index for k in audience)
        found = sorted(readers[message.hash])
        text = seen_text([name(k) for k in found], everyone)
        rows.append({"hash": message.hash, "readers": found, "text": text})
    return rows
