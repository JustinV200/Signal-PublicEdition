"""RoomChat: the `chat` component. Send chat lines and read the chat and agent threads.

Part of chat/. It signs nothing itself: posting goes through the `room_content` component
(looked up on each call, since it starts after this one). The open room, from the same sync
engine, says where the Clears fall.
"""

import time
from collections.abc import Callable
from functools import partial
from pathlib import Path

from signal_rooms.chat.fields import chat_fields
from signal_rooms.chat.labels import short_fingerprint
from signal_rooms.chat.mentions import mentions_me, own_labels
from signal_rooms.chat.order import RoomOrder
from signal_rooms.chat.text import ChatError
from signal_rooms.chat.thread import (
    AGENT_THREAD,
    CHAT_THREAD,
    THREAD_TYPES,
    Message,
    Thread,
    build_thread,
)
from signal_rooms.content import ItemError, LogView
from signal_rooms.files import RoomContent
from signal_rooms.identity import ProfileError, load_profile
from signal_rooms.signing import SignedRecord
from signal_rooms.store import get_room
from signal_rooms.sync import (
    ROOM_NOT_READY,
    ClearMark,
    OpenRoom,
    Segments,
    room_segments,
)


class RoomChat:
    """Chat for the open rooms of this install."""

    def __init__(
        self,
        content: Callable[[], RoomContent | None],
        state_dir: Path,
        own_key: str,
        rooms: Callable[[str], OpenRoom | None],
        clock: Callable[[], float] = time.time,
        folder_missing: Callable[[str], str | None] = lambda room_id: None,
    ) -> None:
        """`content` returns the room_content component, or None while sync isn't running;
        `rooms` returns a room's OpenRoom, or None while it isn't open; `clock` is this PC's
        time, which the thread order judges lines by; `folder_missing` is
        `RoomSet.folder_missing`."""
        self._content = content
        self._rooms = rooms
        self._folder_missing = folder_missing
        self._state_dir = state_dir
        self.own_key = own_key
        self._order = RoomOrder(state_dir, clock)
        # room id -> (the view they were read from, its Clears, the Segments over them)
        self._segments: dict[str, tuple[LogView, tuple[ClearMark, ...], Segments]] = {}

    def _clears(self, room_id: str, room: OpenRoom) -> tuple[tuple[ClearMark, ...], Segments]:
        """`room_segments`, kept until the room's view is rebuilt (its log changed)."""
        with room.lock:
            cached = self._segments.get(room_id)
            if cached is None or cached[0] is not room.view:
                cached = self._segments[room_id] = (room.view, *room_segments(room))
        return cached[1], cached[2]

    def _open(self, room_id: str) -> RoomContent:
        """The content API, once the room is known and sync is running."""
        if get_room(self._state_dir, room_id) is None:
            raise ChatError(f"no room {room_id}")
        missing = self._folder_missing(room_id)
        if missing:
            raise ChatError(missing)
        content = self._content()
        if content is None:
            raise ChatError("sync isn't running")
        return content

    def _open_room(self, room_id: str) -> tuple[RoomContent, OpenRoom]:
        """The content API and the open room, for reading.

        Raises:
            ChatError: no such room, sync isn't running, or the room isn't open yet.
        """
        content = self._open(room_id)
        room = self._rooms(room_id)
        # A log that hasn't arrived still opens, with no create entry.
        if room is None or room.view.room_id is None:
            raise ChatError(ROOM_NOT_READY)
        return content, room

    def send(self, room_id: str, text: object) -> SignedRecord:
        """Post `text` as a signed chat item.

        Raises:
            ChatError: No such room, sync isn't running, bad text, or we may not post now.
            OSError: The item couldn't be written.
        """
        content = self._open(room_id)
        fields = chat_fields(text)  # before posting, so bad text never burns an aseq
        # A refused post still stores a stub and uses an aseq, so ask first.
        if not content.can_post(room_id, "chat"):
            raise ChatError(content.held_words(room_id) or "you can't post in this room now")
        try:
            return content.post(room_id, "chat", fields)
        except ItemError as error:
            raise ChatError(str(error)) from error

    def thread(self, room_id: str, which: str) -> Thread:
        """The `chat` thread (with its Clear notes) or the `agent` thread since the last Clear,
        oldest first.

        Raises:
            ChatError: Unknown thread, no such room, sync isn't running, or the room isn't
                open yet.
        """
        if which not in THREAD_TYPES:
            raise ChatError(f"unknown thread {which}")
        content, room = self._open_room(room_id)
        pairs = [p for kind in THREAD_TYPES[which] for p in content.accepted(room_id, kind)]
        marks, segments = self._clears(room_id, room)
        settler = partial(self._order.settle, room_id)
        if which == AGENT_THREAD:
            return build_thread(pairs, segments, settler=settler)
        return build_thread(pairs, marks=marks, settler=settler)

    def since_clear(self, room_id: str) -> tuple[Message, ...]:
        """The chat thread's `chat` and `compact` lines signed after the last Clear, oldest first.

        It builds the same lines as the `chat` thread, so the saved order isn't disturbed.

        Raises:
            ChatError: No such room, sync isn't running, or the room isn't open yet.
        """
        content, room = self._open_room(room_id)
        kinds = THREAD_TYPES[CHAT_THREAD]
        pairs = [p for kind in kinds for p in content.accepted(room_id, kind)]
        marks, segments = self._clears(room_id, room)
        thread = build_thread(pairs, marks=marks, settler=partial(self._order.settle, room_id))
        # A Clear note has no item head, so it drops out here too.
        current = {r.hash for r, _ in pairs if segments.of(r.body["head"]) == segments.current}
        return tuple(m for m in thread.messages if m.hash in current)

    def agent_stretches(
        self, room_id: str
    ) -> tuple[Thread, list[tuple[ClearMark, tuple[Message, ...]]]]:
        """The agent thread, and each finished stretch of it with the Clear that ended it,
        oldest first, from one pass over the items.

        Raises:
            ChatError: No such room, sync isn't running, or the room isn't open yet.
        """
        content, room = self._open_room(room_id)
        pairs = content.accepted(room_id, AGENT_THREAD)
        marks, segments = self._clears(room_id, room)
        thread = build_thread(pairs, segments, settler=partial(self._order.settle, room_id))
        return thread, list(zip(marks, thread.archived, strict=True))

    def labels(self) -> frozenset[str]:
        """The names that mean us in a @mention; re-read each call as the profile can change."""
        try:
            name = load_profile(self._state_dir).display_name
        except (ProfileError, OSError):
            name = None
        return own_labels(name, self.own_key)

    def message_json(self, message: Message, labels: frozenset[str]) -> dict:
        """One message for the API, with every key always present."""
        return {
            "hash": message.hash,
            "author": message.author,
            "fingerprint": short_fingerprint(message.author),
            "mine": message.author == self.own_key,
            "ts": message.ts,
            "placed_ts": message.placed_ts,
            "kind": message.kind,
            "text": message.text,
            "mentions": list(message.mentions),
            "mentions_me": mentions_me(message.mentions, labels),
            "ask": message.ask,
            "asker": message.asker,
            "runner": message.runner,
            "request": message.request,
        }
