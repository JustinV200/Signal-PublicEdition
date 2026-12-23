"""RoomRuns: rooms' runs on this PC, each id started at most once, ever.

Part of daemon/rooms, behind the room_run_* and room_request* ops. `start` only reserves
the id and returns; a background task checks lane and usage, then launches. `stop` never waits
for it, and works on an id that hasn't started. A run is recorded `stopped` only once nothing
it started is alive. `sweep` ends late runs and retries kills.
"""

import asyncio
import logging
import time
import weakref
from collections.abc import Callable, Coroutine
from typing import TYPE_CHECKING, Any

from claude_sessions.config import load_settings
from claude_sessions.daemon.rooms.owner_check import refuse_unreadable_owner_settings
from claude_sessions.daemon.rooms.questions import RunQuestions
from claude_sessions.daemon.rooms.run_end import end_run_processes
from claude_sessions.daemon.rooms.run_launch import discard, launch
from claude_sessions.daemon.rooms.run_live import (
    LiveRun,
    Refusals,
    cut_answer,
    is_lane_full,
    view,
)
from claude_sessions.daemon.rooms.run_spec import (
    DONE,
    FAILED,
    FULL,
    PAUSED,
    STOPPED,
    TIMED_OUT_WORDS,
    TOO_MANY_WORDS,
    UNKNOWN,
    WORKING,
    RunSpec,
)
from claude_sessions.daemon.rooms.store import RunStore, add_cost, recover
from claude_sessions.daemon.rooms.usage import UsageCheck, refuse_when_paused
from claude_sessions.daemon.session import SessionError

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

NOT_STOPPED_WORDS = "couldn't confirm the run stopped; try again"
NOT_RECORDED_WORDS = "couldn't record the run as stopped; try again"
NOT_STARTED_WORDS = "couldn't start the run on this PC"


class RoomRuns:
    """The daemon's room runs."""

    def __init__(
        self,
        manager: "SessionManager",
        check: UsageCheck = refuse_when_paused,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Clean up after an earlier daemon (store/run_cleanup.py), then watch the agents.

        check refuses (SessionError) when the usage guard says pause; clock is monotonic
        seconds, for the time limits.
        """
        # A proxy: the cache below holds this object, and it mustn't keep its manager alive.
        self._manager = weakref.proxy(manager)
        self._check, self._clock = check, clock
        self._state_dir = load_settings().state_dir
        self._store = RunStore(self._state_dir)
        self.questions = RunQuestions(lambda *e: self._manager.publish(*e), clock)  # no strong ref
        self._live: dict[str, LiveRun] = {}
        self._refused = Refusals()
        self._checking: list[RunSpec] = []  # Runs whose usage check is running.
        # Held from the lane count to the launch, so simultaneous starts can't pass a limit.
        self._lock = asyncio.Lock()
        self._tasks: set[asyncio.Task[None]] = set()
        recover(manager, self._store, self._state_dir)
        manager.add_bus_observer(self._observe)

    def start(self, spec: RunSpec) -> dict[str, Any]:
        """Reserve the id and start it in the background; a known id returns its state.

        Returns:
            {"state", "text", "error"}. Never waits.
        """
        if spec.run in self._live or self._store.read(spec.run) is not None:
            return self.result(spec.policy.room, spec.run)
        self._refused.forget(spec.run)
        live = self._live[spec.run] = LiveRun(spec, self._clock())
        self._spawn(self._launch(live))
        return view(WORKING)

    async def settled(self, run: str) -> str | None:
        """Wait until a just-started run has left its reservation.

        Returns:
            Why nothing was launched, or None (launched, stopped or not live).
        """
        live = self._live.get(run)
        if live is None:
            return None
        await live.settled.wait()
        return live.refusal

    def result(self, room: str, run: str) -> dict[str, Any]:
        """The run as it stands; `unknown` for an id never seen or of another room."""
        live = self._live.get(run)
        if live is not None:
            return live.current() if live.spec.policy.room == room else view(UNKNOWN)
        record = self._store.read(run)
        if record is not None:
            if record["room"] != room:
                return view(UNKNOWN)
            return view(record["state"], record["text"], record["error"])
        return self._refused.get(room, run) or view(UNKNOWN)

    async def stop(self, room: str, run: str) -> dict[str, Any]:
        """Stop a run, or make sure an id that hasn't started never does.

        Returns:
            How it stands now; a finished run keeps its outcome.

        Raises:
            SessionError: Its processes couldn't be confirmed dead, or the stop couldn't be
                recorded (ask again).
            OSError: An unstarted id couldn't be recorded as stopped.
        """
        live = self._live.get(run)
        if live is None:
            is_free = self._store.read(run) is None
            if is_free and not self._refused.is_of_another_room(room, run):
                self._refused.forget(run)
                self._store.write(run, {"room": room, **view(STOPPED)})
        elif live.spec.policy.room == room and live.outcome is None:
            if live.session is None:
                # Recorded first: unrecorded, the id could start after a daemon restart.
                self._store.write(run, {"room": room, **view(STOPPED)})
            else:
                live.is_stopping = True
                try:
                    await end_run_processes(live)
                except Exception as error:
                    logger.warning("Couldn't stop run %s: %r", run, error)
                    raise SessionError(NOT_STOPPED_WORDS) from error
            self._finish(live, STOPPED)  # A no-op when its answer arrived meanwhile.
        self._require_recorded_stop(room, run)
        return self.result(room, run)

    def _require_recorded_stop(self, room: str, run: str) -> None:
        """Try again to save a stop that isn't on disk; SessionError while it still isn't."""
        live = self._live.get(run)
        if live is None or live.spec.policy.room != room or live.is_saved:
            return
        if live.outcome is not None and live.outcome["state"] == STOPPED:
            self._save(live)
            if not live.is_saved:
                raise SessionError(NOT_RECORDED_WORDS)

    async def sweep(self) -> None:
        """End runs past their time, and retry what is left of ended ones. Never blocks."""
        now = self._clock()
        for live in list(self._live.values()):
            if live.outcome is not None:
                self._spawn(self._reap(live))
            elif live.is_stopping:
                self._spawn(self._stop_again(live))
            elif now >= live.deadline(now):
                self._finish(live, FAILED, TIMED_OUT_WORDS)

    async def _launch(self, live: LiveRun) -> None:
        """Check usage, then count the lane and launch unless stopped meanwhile."""
        try:
            if not self._is_reserved(live) or not await self._passes_usage(live):
                return
            async with self._lock:
                if not self._is_reserved(live):
                    return
                if is_lane_full(self._live.values(), live.spec):
                    self._refuse(live, FULL, TOO_MANY_WORDS)
                    return
                self._begin(live)
        finally:
            live.settled.set()

    async def _passes_usage(self, live: LiveRun) -> bool:
        """Refuse a full lane (running checks count, so they can't pile up), then check usage."""
        # No await from the count to the append, so simultaneous starts see each other. A run
        # stopped during its check keeps its place until the check returns (about 25 s at most).
        if is_lane_full(self._live.values(), live.spec, self._checking):
            self._refuse(live, FULL, TOO_MANY_WORDS)
            return False
        self._checking.append(live.spec)
        # Outside the lock: one slow check mustn't hold up every other room.
        try:
            await self._check(load_settings(), self._manager.adapter)
        except Exception as error:
            if self._is_reserved(live):
                self._refuse(live, PAUSED, str(error))
            return False
        finally:
            self._checking.remove(live.spec)
        return True

    def _begin(self, live: LiveRun) -> None:
        """Record the run as working, then launch it."""
        record = {"room": live.spec.policy.room, **view(WORKING)}
        try:
            refuse_unreadable_owner_settings()
            self._store.write(live.spec.run, record)
            live.is_launched = True
            launch(self._manager, live, self._state_dir, self.questions)
        except Exception as error:
            logger.warning("Run %s didn't launch: %r", live.spec.run, error)
            # The words reach other members, and an OSError's name this PC's paths.
            words = NOT_STARTED_WORDS if isinstance(error, OSError) else str(error)
            live.refusal = words
            self._finish(live, FAILED, words)

    def _is_reserved(self, live: LiveRun) -> bool:
        """Whether the run still waits to be launched: not stopped or timed out."""
        return self._live.get(live.spec.run) is live and live.outcome is None

    def _refuse(self, live: LiveRun, state: str, words: str) -> None:
        """Nothing started and the id stays free; `result` can read why."""
        live.refusal = words
        del self._live[live.spec.run]
        self._refused.add(live.spec.run, live.spec.policy.room, view(state, error=words))

    def _observe(self, event: dict[str, Any]) -> None:
        """Bus observer: a run's outcome is written in the same step that sees it."""
        live = self._live.get(event["agent"])
        if live is None or live.outcome is not None:
            return
        ended = live.observe(event, self._clock())
        # A stop makes the turn fail; only a real answer beats it.
        if ended is not None and (ended[0] == DONE or not live.is_stopping):
            self._finish(live, *ended)

    def _finish(self, live: LiveRun, state: str, error: str | None = None) -> None:
        """Set the outcome once, save it, and start cleaning up."""
        if live.outcome is not None:
            return
        live.outcome = view(state, cut_answer(live.text), error)
        self._save(live)
        add_cost(self._state_dir, live)
        self._spawn(self._reap(live))

    def _save(self, live: LiveRun) -> None:
        """Write the outcome; a failed write is retried by the sweep."""
        try:
            self._store.write(
                live.spec.run, {"room": live.spec.policy.room, **(live.outcome or {})}
            )
            live.is_saved = True
        except OSError:
            logger.exception("Couldn't save the outcome of run %s", live.spec.run)

    async def _reap(self, live: LiveRun) -> None:
        """Kill an ended run's processes, then let it go."""
        try:
            await end_run_processes(live)
        except Exception as error:
            logger.warning("Run %s isn't gone yet: %r", live.spec.run, error)
            return
        if not live.is_saved:
            self._save(live)
        if live.is_saved and self._live.get(live.spec.run) is live:
            del self._live[live.spec.run]
            await discard(self._manager, live, self._state_dir)

    async def _stop_again(self, live: LiveRun) -> None:
        """Retry a stop whose kill failed."""
        try:
            await end_run_processes(live)
        except Exception as error:
            logger.warning("Run %s still isn't stopped: %r", live.spec.run, error)
            return
        self._finish(live, STOPPED)

    def _spawn(self, work: Coroutine[Any, Any, None]) -> None:
        """Run work in the background, keeping a reference until it ends."""
        task = asyncio.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)


_CACHE: "weakref.WeakKeyDictionary[Any, RoomRuns]" = weakref.WeakKeyDictionary()


def room_runs(manager: "SessionManager") -> RoomRuns:
    """The room runs service of this manager (one each, made on first use)."""
    service = _CACHE.get(manager)
    if service is None:
        service = _CACHE[manager] = RoomRuns(manager)
    return service
