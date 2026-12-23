"""The chat worker: keeps chat.md and agent.md fresh in every member room's folder.

It publishes the `chat` component (RoomChat) for the routes. `room_content` and `sync` are
looked up at call time, never in `make`: workers start in name order, so `chat` starts before
`sync`.
"""

import logging
import threading

from signal_rooms.chat import ChatCache, ChatError, RoomChat
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.store import StoreError, load_rooms
from signal_rooms.sync import OpenRoom

log = logging.getLogger(__name__)
RENDER_EVERY_S = 2.0


class ChatWorker:
    """Renders the thread files of every member room on a timer."""

    name = "chat"

    def __init__(self, context: DaemonContext, chat: RoomChat) -> None:
        self._context = context
        self._chat = chat
        self._cache = ChatCache()

    def tick_all(self) -> None:
        """Refresh every member room once; one bad room never stops the others."""
        if self._context.components.get("room_content") is None:
            return
        try:
            rooms = load_rooms(self._context.state_dir)
        except (OSError, StoreError) as error:
            log.warning("chat: can't read the rooms index: %s", error)
            return
        for room in rooms:
            if room.status != "member":
                continue
            try:
                self._cache.refresh(room, self._chat)
            except ChatError:
                continue  # not open yet: its chat.md and agent.md stay as they are
            except Exception:  # one bad room must not stop the others
                log.exception("chat: room %s failed", room.room_id)

    def run(self, stop: threading.Event) -> None:
        """Render until `stop` is set."""
        while not stop.wait(RENDER_EVERY_S):
            self.tick_all()


def make(context: DaemonContext) -> ChatWorker:
    """Build the worker and publish `RoomChat` as the `chat` component."""

    def open_room(room_id: str) -> OpenRoom | None:
        engine = context.components.get("sync")
        return None if engine is None else engine.rooms.get(room_id)

    def folder_missing(room_id: str) -> str | None:
        engine = context.components.get("sync")
        return None if engine is None else engine.rooms.folder_missing(room_id)

    chat = RoomChat(
        lambda: context.components.get("room_content"),
        context.state_dir,
        context.identity.identity_public_key,
        open_room,
        folder_missing=folder_missing,
    )
    context.add_component("chat", chat)
    return ChatWorker(context, chat)
