"""AskService: the daemon's `ask` component. Queues questions, runs them and keeps answers.

Part of code/ask. `offer` and `result` run on the inbox thread: `offer` only touches memory, and
`result` reads the linked repos before it hands an answer out. `run` does the work on the worker's
thread, one ask at a time. Nothing is persisted: after a restart the asker sees "unknown".
"""

import logging
import queue
import threading
import time
from collections import OrderedDict, deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from signal_rooms.choices import agreed
from signal_rooms.code.ask.job import JobDeps, Source, answer, still_shared
from signal_rooms.code.ask.model import (
    DONE,
    FAILED,
    NO_ANSWER,
    QUEUED,
    TOO_MANY,
    UNKNOWN,
    WORKING,
    Ask,
    Outcome,
    Refused,
)
from signal_rooms.code.repos import RepoError
from signal_rooms.sync import SyncEngine

logger = logging.getLogger(__name__)

MAX_OPEN_PER_MEMBER = 1  # per room
MAX_OPEN = 2
MAX_PER_HOUR = 20  # per member
HOUR_S = 3600
KEEP_S = 3600
MAX_KEPT = 64
QUEUE_WAIT_S = 0.5

Key = tuple[str, str, str]  # room, sender, ask id


class AskService:
    """Answers members' questions about our code, within the limits."""

    def __init__(
        self,
        engine: SyncEngine,
        state_dir: Path,
        sessions: Any,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.deps = JobDeps(engine, state_dir, sessions, clock)
        self._clock = clock
        self._lock = threading.Lock()
        self._queue: queue.Queue[Ask] = queue.Queue()
        self._open: dict[Key, str] = {}
        self._done: OrderedDict[Key, tuple[float, Outcome, Source | None]] = OrderedDict()
        self._recent: dict[str, deque[float]] = {}

    def offer(self, ask: Ask) -> str:
        """Queue a question and return its state; a repeated id starts nothing.

        Raises:
            Refused: the member or this machine has too many already.
        """
        key = (ask.room, ask.sender, ask.ask)
        with self._lock:
            known = self._lookup(key)
            if known is not None:
                return known.state
            recent = self._recent.setdefault(ask.sender, deque())
            while recent and self._clock() - recent[0] >= HOUR_S:
                recent.popleft()
            mine = sum(1 for other in self._open if other[:2] == key[:2])
            if (
                mine >= MAX_OPEN_PER_MEMBER
                or len(self._open) >= MAX_OPEN
                or len(recent) >= MAX_PER_HOUR
            ):
                raise Refused(TOO_MANY)
            recent.append(self._clock())
            self._open[key] = QUEUED
        self._queue.put(ask)
        return QUEUED

    def result(self, room: str, sender: str, ask_id: str) -> Outcome:
        """The sender's own ask; anyone else's id, or a forgotten one, is "unknown".

        An answer is checked against the rules again before it is handed out. One that no longer
        passes is dropped for good.
        """
        key = (room, sender, ask_id)
        with agreed(self.deps.engine, room):  # the room's lock comes before ours
            with self._lock:
                outcome = self._lookup(key) or Outcome(UNKNOWN)
                source = self._done[key][2] if outcome.state == DONE else None
            if source is None or self._may_send(room, source):
                return outcome
            dropped = Outcome(FAILED, error=NO_ANSWER)
            with self._lock:
                if key in self._done:
                    self._done[key] = (self._done[key][0], dropped, None)
            return dropped

    def _may_send(self, room: str, source: Source) -> bool:
        try:
            return still_shared(self.deps, room, source)
        except RepoError as error:
            logger.warning("ask: room %s: %s", room[:8], error)
            return False

    def run(self, stop: threading.Event) -> None:
        """Answer queued questions until `stop` is set."""
        while not stop.is_set():
            self.run_next(stop, QUEUE_WAIT_S)

    def run_next(self, stop: threading.Event, wait_s: float = 0.0) -> None:
        """Answer the next queued question, if one arrives within `wait_s` (tests call this)."""
        try:
            ask = self._queue.get(timeout=wait_s) if wait_s else self._queue.get_nowait()
        except queue.Empty:
            return
        key = (ask.room, ask.sender, ask.ask)
        with self._lock:
            self._open[key] = WORKING
        outcome, source = self._answer(ask, stop)
        with self._lock:
            del self._open[key]
            self._done[key] = (self._clock(), outcome, source)
            while len(self._done) > MAX_KEPT:
                self._done.popitem(last=False)

    def _answer(self, ask: Ask, stop: threading.Event) -> tuple[Outcome, Source | None]:
        """The job's outcome and what it was made from; a failure becomes one of the fixed words."""
        try:
            return answer(self.deps, ask, stop)
        except Refused as error:
            return Outcome(FAILED, error=str(error)), None
        except Exception:  # details can hold local paths: they go to our log only
            logger.exception("ask: room %s: couldn't answer", ask.room[:8])
            return Outcome(FAILED, error=NO_ANSWER), None

    def _lookup(self, key: Key) -> Outcome | None:
        """The ask's outcome so far (call with the lock held); old answers are dropped."""
        while self._done and self._clock() - next(iter(self._done.values()))[0] >= KEEP_S:
            self._done.popitem(last=False)
        if key in self._open:
            return Outcome(self._open[key])
        kept = self._done.get(key)
        return kept[1] if kept else None
