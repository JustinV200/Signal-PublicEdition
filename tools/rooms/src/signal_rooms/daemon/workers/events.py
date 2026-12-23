"""The events worker: fills the room event feed and puts the important events in the brief.

It publishes the `events` component once its database is open. `events` sorts before `sync`, so
the components it reads are looked up at tick time. The brief runs on a helper thread, so a slow
brief never delays the feed.
"""

import logging
import sqlite3
import threading

from signal_rooms.daemon.context import DaemonContext
from signal_rooms.events import BriefSender, Collector, EventFeed, lookup_names, pick_runner
from signal_rooms.events.model import RoomNames
from signal_rooms.events.store import EventStore, open_database

log = logging.getLogger(__name__)
TICK_EVERY_S = 2.0
OPEN_RETRY_S = 10.0
SENDER_JOIN_S = 5.0
DB_FILE = "events.db"


class EventsWorker:
    """Collects on this thread and sends to the brief on a second one."""

    name = "events"

    def __init__(self, context: DaemonContext) -> None:
        self._context = context

    def run(self, stop: threading.Event) -> None:
        """Open the feed, tick until `stop` is set, then close the database."""
        store = self._open(stop)
        if store is None:
            return
        collector, sender = self._publish(store)
        helper = threading.Thread(
            target=_send_until, args=(sender, stop), name="events-brief", daemon=True
        )
        helper.start()
        while not stop.wait(TICK_EVERY_S):
            collector.tick()
        # Accepted limit: a send still running after this ends with the process before its result
        # is stored, so it repeats after the restart. A double entry beats a lost one.
        helper.join(SENDER_JOIN_S)
        if not helper.is_alive():  # else it still has to record the entry it is sending
            store.close()

    def _open(self, stop: threading.Event) -> EventStore | None:
        """The database, retried while it is locked or unwritable; None when stopped first."""
        failed = False
        while not stop.is_set():
            try:
                return EventStore(open_database(self._context.state_dir / DB_FILE))
            except (OSError, sqlite3.Error) as error:
                if not failed:
                    log.warning("events: can't open the feed yet: %s", error)
                failed = True
                stop.wait(OPEN_RETRY_S)
        return None

    def _publish(self, store: EventStore) -> tuple[Collector, BriefSender]:
        """Publish the feed as `events` and build what fills and drains it."""
        context = self._context

        def names(room_id: str) -> RoomNames:
            engine = context.components.get("sync")
            room = None if engine is None else engine.rooms.get(room_id)
            return RoomNames() if room is None else lookup_names(room)

        feed = EventFeed(store, names, context.identity.identity_public_key)
        context.add_component("events", feed)
        sender = BriefSender(store, feed, pick_runner(context.state_dir))
        return Collector(context, feed, store), sender


def _send_until(sender: BriefSender, stop: threading.Event) -> None:
    while not stop.wait(TICK_EVERY_S):
        try:
            sender.send_pending(stop)
        except Exception:  # the brief must never take the thread down
            log.exception("events: sending to the brief failed")


def make(context: DaemonContext) -> EventsWorker:
    """Build the worker; `run` opens the database."""
    return EventsWorker(context)
