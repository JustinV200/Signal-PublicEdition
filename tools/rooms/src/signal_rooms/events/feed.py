"""EventFeed: the public face of the feed, published as the `events` component.

Part of events/. It validates and caps what producers push, turns sequence numbers into cursors
and looks names up when an event is read.
"""

import json
import re
import time
from collections.abc import Callable, Collection, Sequence
from dataclasses import replace

from signal_rooms.chat.labels import short_fingerprint
from signal_rooms.events.model import (
    KINDS,
    MAX_SHARED_CHARS,
    MAX_SHARED_PATHS,
    MAX_STRING_CHARS,
    MAX_TEXT_CHARS,
    Event,
    EventError,
    Found,
    RoomNames,
    RoomRow,
    cap_text,
)
from signal_rooms.events.names import name_of
from signal_rooms.events.store import BRIEF_NONE, BRIEF_PENDING, EventStore, Query, Row

DEFAULT_PAGE = 50
MAX_PAGE = 200
MAX_PAGE_BYTES = 512 * 1024  # of a reply as the daemon sends it: JSON with non-ASCII escaped
_ENVELOPE_BYTES = 200  # the reply around its events
_CURSOR = re.compile(r"([0-9a-f]{8})-([0-9]{1,15})")
_MAX_TS = 2**62  # a signer can claim any time; sqlite holds only 64 bits
_THREAD_KINDS = ("message", "mention")


def _capped_paths(paths: Sequence) -> tuple[list[str], bool]:
    """The first paths that fit the count and total caps, and whether anything was cut."""
    kept: list[str] = []
    cut, left = len(paths) > MAX_SHARED_PATHS, MAX_SHARED_CHARS
    for path in paths[:MAX_SHARED_PATHS]:
        short, was_cut = cap_text(str(path), MAX_STRING_CHARS)
        if len(short) > left:
            return kept, True
        kept.append(short)
        cut, left = cut or was_cut, left - len(short)
    return kept, cut


def _fitting(events: list[dict]) -> list[dict]:
    """The first events whose reply stays within MAX_PAGE_BYTES, and always at least one."""
    size = _ENVELOPE_BYTES
    for count, event in enumerate(events):
        size += len(json.dumps(event)) + 2  # and its separator
        if count and size > MAX_PAGE_BYTES:
            return events[:count]
    return events


def _capped(data: dict) -> dict:
    """`data` with every string cut to its cap; a cut `text` or path list sets `truncated`."""
    out: dict = {}
    cut = False
    for name, value in data.items():
        if name == "text":
            out[name], was_cut = cap_text(str(value), MAX_TEXT_CHARS)
            cut = cut or was_cut
        elif isinstance(value, str):
            out[name] = cap_text(value, MAX_STRING_CHARS)[0]
        elif isinstance(value, list | tuple):
            out[name], was_cut = _capped_paths(value)
            cut = cut or was_cut
        else:
            out[name] = value
    if "text" in out:
        out["truncated"] = cut
    return out


class EventFeed:
    """Add events and read them back by cursor."""

    def __init__(
        self,
        store: EventStore,
        names: Callable[[str], RoomNames],
        own_key: str,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """`names` looks up a room's names; `own_key` is our identity key (64 hex)."""
        self._store = store
        self._names = names
        self._clock = clock
        self.own_key = own_key
        self._feed_id = store.feed_id()

    def add(
        self,
        room: str,
        found: Sequence[Found],
        silent: Collection[str] = (),
        baseline: RoomRow | None = None,
    ) -> None:
        """Store what's new in `found` (keys in `silent` are only remembered), and with it the
        room's `baseline` on its first pass.

        Raises:
            EventError: an unknown kind.
        """
        rows = [self._row(item) for item in found]
        self._store.add(room, rows, int(self._clock()), silent, baseline)

    def _row(self, item: Found) -> Row:
        if item.kind not in KINDS:
            raise EventError(f"unknown event kind {item.kind}")
        data = _capped(dict(item.data))
        thread = "events"
        if item.kind in _THREAD_KINDS:
            thread = str(data.get("thread", "chat"))
        elif item.kind == "file_shared" and item.who == self.own_key:
            thread = ""  # our own share isn't unread
        # Known not to be brief news, so they mustn't fill the queue.
        quiet = item.kind == "message" or (item.kind == "file_shared" and item.who != self.own_key)
        brief = BRIEF_NONE if quiet else BRIEF_PENDING
        found = replace(item, data=data, ts=max(0, min(int(item.ts), _MAX_TS)))
        return Row(found, thread, brief)

    def _cursor(self, seq: int) -> str:
        return f"{self._feed_id}-{seq}"

    def _parse(self, cursor: str) -> tuple[bool, int]:
        """(made by this feed, sequence number).

        Raises:
            EventError: it isn't a cursor.
        """
        match = _CURSOR.fullmatch(cursor)
        if match is None:
            raise EventError("that isn't an event cursor")
        return match[1] == self._feed_id, int(match[2])

    def page(
        self, since: str | None, limit: int, room: str | None = None, kinds: Sequence[str] = ()
    ) -> dict:
        """Events after `since` (or the newest page), the next cursor, `more` and `reset`.

        `more` after a cursor: newer matching events are stored past the returned one. On a
        newest page (no `since`, or `reset`): a matching stored event isn't in the reply.
        A page too large to send ends early: `more` is set and the cursor is its last event's.

        Raises:
            EventError: `since` isn't a cursor.
        """
        seq, foreign = None, False
        if since is not None:
            ours, number = self._parse(since)
            seq, foreign = (number, False) if ours else (None, True)
        page = self._store.read(Query(seq, limit, room, kinds))
        looked: dict[str, RoomNames] = {}
        events = [self.to_json(event, looked) for event in page.events]
        sent = _fitting(events)
        cut = len(sent) < len(events)
        return {
            "events": sent,
            "cursor": sent[-1]["id"] if cut else self._cursor(page.cursor),
            "more": page.more or cut,
            "reset": page.reset or foreign,
        }

    def to_json(self, event: Event, looked: dict[str, RoomNames] | None = None) -> dict:
        """The event as every surface shows it; `looked` caches names across events."""
        looked = {} if looked is None else looked
        if event.room not in looked:
            looked[event.room] = self._names(event.room)
        names = looked[event.room]
        return {
            "id": self._cursor(event.seq),
            "room": event.room,
            "room_name": names.room_name,
            "kind": event.kind,
            "who": event.who,
            "who_name": None if event.who is None else name_of(names, event.who),
            "who_key": None if event.who is None else short_fingerprint(event.who),
            "ts": event.ts,
            "seen_at": event.seen_at,
            "data": dict(event.data),
        }

    def unread(self) -> dict:
        """`{room: {chat, agent, mentions, events}}` past the read marks."""
        rooms: dict[str, dict[str, int]] = {}
        for room, kind, thread, count in self._store.unread_rows():
            totals = rooms.setdefault(room, {"chat": 0, "agent": 0, "mentions": 0, "events": 0})
            totals[thread] += count
            if kind == "mention":
                totals["mentions"] += count
        return rooms

    def mark_read(self, room: str, thread: str, cursor: str) -> None:
        """Mark the room's `thread` read up to `cursor`.

        Raises:
            EventError: a cursor from another feed or past the newest event.
        """
        ours, seq = self._parse(cursor)
        if not ours or seq > self._store.head():
            raise EventError("that cursor isn't from this feed")
        self._store.mark_read(room, thread, seq)
