"""The agent worker: ticks the room agent of every room and answers offers.

`agent` sorts before `sync` and `chat`, so the thread waits for them. A room with a run in hand
gets a thread of its own, so one room's slow sessions call never delays another's stop. So does a
room running another member's request (agent/requests/). On shutdown the runs go on in sessions;
the next start carries on by their ids.
"""

import logging
import threading

from signal_rooms.agent import OFFER_METHOD, AskerQuestions, RoomAgent
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.paths import ROOM_ID_PATTERN
from signal_rooms.sessions_cli import SessionsCli
from signal_rooms.store import StoreError, load_rooms

log = logging.getLogger(__name__)

WAIT_FOR_SYNC_S = 0.5
TICK_EVERY_S = 2.0
ROOM_TICK_S = 1.0
QUESTION_EVERY_S = 6.0  # sessions closes a question nobody polled for 30 s
JOIN_S = 2.0
NEEDED = ("sync", "room_content", "chat")


class AgentWorker:
    """Drives the `room_agent` component."""

    name = "agent"

    def __init__(self, context: DaemonContext, agent: RoomAgent) -> None:
        self._context = context
        self._agent = agent
        self._registered = False  # a crashed worker is run again; a method registers once
        self._threads: dict[str, threading.Thread] = {}
        self._help_threads: dict[str, threading.Thread] = {}
        self._published: set[str] = set()
        self._ask_thread: threading.Thread | None = None
        self._asker = AskerQuestions(context, lambda room: agent.runner(room).port, agent.sessions)

    def run(self, stop: threading.Event) -> None:
        """Wait for sync, then tick until `stop` is set."""
        while not all(name in self._context.components for name in NEEDED):
            if stop.wait(WAIT_FOR_SYNC_S):
                return
        if not self._registered:
            engine = self._context.components["sync"]
            engine.register_rpc(OFFER_METHOD, self._agent.offers.handle, "read_only_agent")
            self._registered = True
        if self._ask_thread is None or not self._ask_thread.is_alive():  # it outlives a crash
            self._ask_thread = threading.Thread(
                target=self._ask_owner, args=(stop,), name="ask-owner", daemon=True
            )
            self._ask_thread.start()
        while not stop.wait(TICK_EVERY_S):
            self.tick_all(stop)
        for thread in [self._ask_thread, *self._threads.values(), *self._help_threads.values()]:
            thread.join(JOIN_S)

    def _ask_owner(self, stop: threading.Event) -> None:
        """Poll the questions for this PC's owner until `stop` is set."""
        while not stop.wait(QUESTION_EVERY_S):
            try:
                self._asker.tick()
            except Exception:  # the next pass may work
                log.exception("agent: asking the owner failed")

    def _room_ids(self) -> set[str]:
        """Every open member room, and every room whose agent file may have an unfinished row."""
        engine = self._context.components["sync"]
        try:
            rooms = load_rooms(self._context.state_dir)
        except (OSError, StoreError) as error:
            log.warning("agent: can't read the rooms index: %s", error)
            rooms = []
        ids = {r.room_id for r in rooms if r.status == "member" and engine.rooms.get(r.room_id)}
        for path in (self._context.state_dir / "rooms").glob("*/agent.json"):
            room_id = path.parent.name
            if (
                ROOM_ID_PATTERN.fullmatch(room_id)
                and self._agent.runner(room_id).state.unfinished()
            ):
                ids.add(room_id)
        return ids

    def tick_all(self, stop: threading.Event) -> None:
        """Publish each room's facts and tick the idle ones; one bad room never stops the
        others."""
        room_ids = self._room_ids()
        for room_id in self._published - room_ids:
            self._agent.offers.publish(room_id, None)
        self._published = room_ids
        for room_id in sorted(room_ids):
            try:
                self._tick_room(room_id, stop)
            except Exception:  # one bad room must not stop the others
                log.exception("agent: room %s failed", room_id[:8])
        # A room that was left still has its helper's runs to stop.
        for room_id in sorted(room_ids | self._agent.helping()):
            try:
                self._tick_helper(room_id, stop)
            except Exception:  # one bad room must not stop the others
                log.exception("agent: room %s failed", room_id[:8])

    def _is_open(self, room_id: str) -> bool:
        return room_id in self._published and bool(
            self._context.components["sync"].rooms.get(room_id)
        )

    def _tick_helper(self, room_id: str, stop: threading.Event) -> None:
        thread = self._help_threads.get(room_id)
        if thread is not None and thread.is_alive():
            return
        if room_id not in self._agent.helping():
            if self._is_open(room_id):
                self._agent.tick_help(room_id, True)
            return
        thread = threading.Thread(
            target=self._follow_help,
            args=(room_id, stop),
            name=f"help-{room_id[:8]}",
            daemon=True,
        )
        self._help_threads[room_id] = thread
        thread.start()

    def _follow_help(self, room_id: str, stop: threading.Event) -> None:
        """Tick one room's helper every second while it has a run in hand."""
        while not stop.is_set():
            try:
                self._agent.tick_help(room_id, self._is_open(room_id))
            except Exception:  # the next tick may work
                log.exception("agent: room %s failed", room_id[:8])
            if room_id not in self._agent.helping():
                return
            stop.wait(ROOM_TICK_S)

    def _tick_room(self, room_id: str, stop: threading.Event) -> None:
        self._agent.publish(room_id)
        thread = self._threads.get(room_id)
        if thread is not None and thread.is_alive():
            return
        runner = self._agent.runner(room_id)
        if not runner.state.unfinished():
            runner.tick()
            return
        thread = threading.Thread(
            target=self._follow, args=(room_id, stop), name=f"agent-{room_id[:8]}", daemon=True
        )
        self._threads[room_id] = thread
        thread.start()

    def _follow(self, room_id: str, stop: threading.Event) -> None:
        """Tick one room every second until nothing in it is unfinished."""
        runner = self._agent.runner(room_id)
        while not stop.is_set():
            try:
                runner.tick()
            except Exception:  # the next tick may work; the rows are on disk
                log.exception("agent: room %s failed", room_id[:8])
            if not runner.state.unfinished():
                return
            stop.wait(ROOM_TICK_S)


def make(context: DaemonContext) -> AgentWorker:
    """Build the component, publish it as `room_agent` and return the worker."""
    agent = RoomAgent(context, SessionsCli(context.test_signing))
    context.add_component("room_agent", agent)
    return AgentWorker(context, agent)
