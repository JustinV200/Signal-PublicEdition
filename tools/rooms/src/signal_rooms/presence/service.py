"""PresenceService: the `presence` component. Connects frames, the tracker, typing and receipts.

Part of presence/. Lock rule: no room lock (engine lookups through live_room, chat.thread,
content calls) is ever taken while a presence lock is held. Frame handlers run on the inbox
thread under the room's lock, so they only update memory.
"""

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from signal_rooms.chat import RoomChat
from signal_rooms.presence.errors import PresenceError
from signal_rooms.presence.frames import (
    Heartbeats,
    Outbox,
    heartbeat_nodes,
    known_member_nodes,
    live_room,
    member_nodes,
    register_frames,
)
from signal_rooms.presence.receipts import (
    LiveMarks,
    Mark,
    ReceiptBook,
    post_batch,
    reading_of,
)
from signal_rooms.presence.settings import (
    PresenceSettings,
    SeenFile,
    load_settings,
    save_settings,
)
from signal_rooms.presence.tracker import PresenceTracker
from signal_rooms.presence.typing_state import OwnTyping, TypingState
from signal_rooms.sync import SyncEngine

log = logging.getLogger(__name__)


class PresenceService:
    """Online state, typing and read receipts of the open rooms."""

    def __init__(
        self,
        engine: Callable[[], SyncEngine | None],
        chat: Callable[[], RoomChat | None],
        state_dir: Path,
        own_key: str,
        clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
    ) -> None:
        """`engine` and `chat` return None until those components exist."""
        self.engine, self.chat, self.own_key = engine, chat, own_key
        self._state_dir = state_dir
        self.settings = load_settings(state_dir)
        self.tracker = PresenceTracker(clock, wall)
        self._seen_file = SeenFile(state_dir, self.tracker, clock)
        self.typers = TypingState(clock)
        self.book = ReceiptBook(clock)
        self._own_typing = OwnTyping(clock)
        self._heartbeats = Heartbeats(clock)
        self._lock = threading.Lock()  # orders our own sends against the settings switches
        self.outbox = Outbox(self._link, self._answered, self._heartbeats.failed)
        self._live_marks = LiveMarks(self._lock, self._room_nodes, self._put_mark, clock)

    def _link(self):
        engine = self.engine()
        return engine.link() if engine else None

    def _engine(self) -> SyncEngine:
        engine = self.engine()
        if engine is None:
            raise PresenceError("sync isn't running")
        return engine

    def _answered(self, node: str) -> None:
        self.tracker.heard(node)
        self._heartbeats.answered(node)

    def _online_nodes(self, engine: SyncEngine, room_id: str) -> list[str]:
        """Online member nodes of a live room ([] for any other room). Takes the room's lock."""
        room = live_room(engine, room_id)
        nodes = member_nodes(engine, room) if room else []
        return [n for n in nodes if self.tracker.is_online(n)]

    def _room_nodes(self, room_id: str) -> list[str]:
        engine = self.engine()
        return self._online_nodes(engine, room_id) if engine else []

    def _put_mark(self, node: str, room_id: str, mark: Mark) -> None:
        body = {"thread": mark.thread, "author": mark.author, "aseq": mark.aseq}
        self.outbox.put(node, "receipt", room_id, body)

    def register(self, engine: SyncEngine) -> None:
        """Answer the presence, typing and receipt frames (call once per engine)."""
        register_frames(engine, self.tracker, self.typers, self.book, self._answered)

    # ---- the timer ----

    def tick(self) -> None:
        """Every second: due heartbeats, held live marks, receipt batches, the last-seen file."""
        engine = self.engine()
        if engine is None:
            return
        for node in self._heartbeats.due(heartbeat_nodes(engine)):
            self.outbox.put(node, "presence", None, {"online": True})
        self._live_marks.flush()
        self._post_batches(engine)
        if self._seen_file.is_due():
            self._seen_file.save(known_member_nodes(engine))

    def _post_batches(self, engine: SyncEngine, force: bool = False) -> None:
        for room_id in self.book.due(force):
            post_batch(engine.content, self.book, room_id)

    def close(self) -> None:
        """On a clean stop: store what's unsaved and say goodbye (best effort)."""
        engine = self.engine()
        if engine is not None:
            self._post_batches(engine, force=True)
            self._seen_file.save(known_member_nodes(engine))
            for node in heartbeat_nodes(engine):
                if self.tracker.is_online(node):
                    self.outbox.put(node, "presence", None, {"online": False})
        self.outbox.close()

    # ---- what we do ----

    def typing(self, room_id: str, on: bool) -> None:
        """The user is typing (call as they type) or stopped.

        Raises:
            PresenceError: sync isn't running or there is no such room.
        """
        engine = self._engine()
        if engine.rooms.get(room_id) is None:
            raise PresenceError("no such room")
        if not on:
            self.stop_typing(room_id)
            return
        nodes = self._online_nodes(engine, room_id)
        with self._lock:
            if not self.settings.typing or not nodes or not self._own_typing.is_due(room_id):
                return
            self._own_typing.sent(room_id)
            self._send(nodes, "typing", room_id, {"typing": True})

    def stop_typing(self, room_id: str) -> None:
        """Tell the others we stopped, if they may still show us typing. Never raises."""
        engine = self.engine()
        if engine is None:
            return
        nodes = self._online_nodes(engine, room_id)
        with self._lock:
            if self._own_typing.stop(room_id):
                self._send(nodes, "typing", room_id, {"typing": False})

    def _send(self, nodes: list[str], frame_type: str, room_id: str, body: dict) -> None:
        for node in nodes:
            self.outbox.put(node, frame_type, room_id, body)

    def read(self, room_id: str, thread: str, item_hash: str) -> bool:
        """The user has read `thread` up to the message `item_hash`; True if our mark moved.

        Raises:
            PresenceError: sync isn't running, or no such thread or message.
            ChatError: no such room, or it isn't open yet.
        """
        engine, chat = self._engine(), self.chat()
        if chat is None:
            raise PresenceError("chat isn't running")
        reading = reading_of(chat, engine.content, room_id, thread, item_hash)
        if live_room(engine, room_id) is None:
            return False
        mark = reading.mark
        with self._lock:
            if not self.settings.receipts or not self.book.advance(
                room_id, reading.messages, mark, reading.stored
            ):
                return False
            self._live_marks.hold(room_id, mark)
        self._live_marks.flush()  # at once, unless one for this thread just left
        return True

    def update_settings(self, typing: bool | None, receipts: bool | None) -> PresenceSettings:
        """Change either switch (None: leave it) and return both.

        Raises:
            PresenceError: the settings couldn't be saved.
        """
        changes = {k: v for k, v in (("typing", typing), ("receipts", receipts)) if v is not None}
        with self._lock:
            typing_in = self._own_typing.rooms()
            new = replace(self.settings, **changes)
            if changes:
                try:
                    save_settings(self._state_dir, new)
                except OSError as error:
                    raise PresenceError(f"can't save the settings: {error}") from error
            self.settings = new
            if not new.receipts:
                self.book.forget_own()
                self._live_marks.clear()
                self.outbox.drop("receipt")
        if not new.typing:
            for room_id in typing_in:
                self.stop_typing(room_id)
        return new
