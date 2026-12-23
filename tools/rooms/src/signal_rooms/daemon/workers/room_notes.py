"""The room notes worker: ticks the notes of every member room, one at a time.

It publishes the `room_notes` component. One thread: a cleanup run holds up only other rooms'
notes, never the room agent.
"""

import logging
import threading

from signal_rooms.daemon.context import DaemonContext
from signal_rooms.room_notes import RoomNotes
from signal_rooms.sessions_cli import SessionsCli
from signal_rooms.store import StoreError, load_rooms

log = logging.getLogger(__name__)

TICK_EVERY_S = 10.0
NEEDED = ("sync", "chat", "room_content", "room_agent")


class RoomNotesWorker:
    """Drives the `room_notes` component."""

    name = "room_notes"

    def __init__(self, context: DaemonContext, notes: RoomNotes) -> None:
        self._context = context
        self._notes = notes

    def tick_all(self, stop: threading.Event) -> None:
        """Tick every member room once."""
        if not all(name in self._context.components for name in NEEDED):
            return
        try:
            rooms = load_rooms(self._context.state_dir)
        except (OSError, StoreError) as error:
            log.warning("notes: can't read the rooms index: %s", error)
            return
        for room in rooms:
            if stop.is_set():
                return
            if room.status == "member":
                self._notes.tick(room.room_id)

    def run(self, stop: threading.Event) -> None:
        """Tick until `stop` is set."""
        self._notes.stopping = stop
        while not stop.wait(TICK_EVERY_S):
            self.tick_all(stop)


def make(context: DaemonContext) -> RoomNotesWorker:
    """Build the component, publish it as `room_notes` and return the worker."""
    notes = RoomNotes(context, SessionsCli(context.test_signing))
    context.add_component("room_notes", notes)
    return RoomNotesWorker(context, notes)
