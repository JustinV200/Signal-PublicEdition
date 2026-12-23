"""RoomNotes: the `room_notes` component. Decides when a cleanup run is due and runs it.

Part of room_notes/. The run is a small model in an empty folder at Read-only agent trust with no
picked tools. A room whose agent this PC doesn't use never starts one. `tick` is called from one
thread only.
"""

import logging
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from signal_rooms.agent.port import NotReady, ids
from signal_rooms.agent.rules import Facts, RunPolicy
from signal_rooms.chat import Message
from signal_rooms.log.rules import effective_mode
from signal_rooms.room_notes.cleanup import Batch, apply, next_batch, prompt
from signal_rooms.room_notes.render import write_file
from signal_rooms.room_notes.store import Note, NotesBroken, NotesData, NotesStore
from signal_rooms.sessions_cli import RunSpec, SessionsCli, SessionsError

logger = logging.getLogger(__name__)

DAY_S = 86_400
USED_WITHIN_S = 30 * DAY_S
GAP_S = 60
MAX_RUNS_A_DAY = 40
RUN_MAX_S = 120
WAIT_MAX_S = 180
POLL_S = 3.0
MODEL = "haiku"
POLICY = RunPolicy("read_only_agent", (), False)


class RoomNotes:
    """The notes of this PC's rooms."""

    def __init__(
        self, context: Any, sessions: SessionsCli, clock: Callable[[], float] = time.time
    ) -> None:
        """`context` is the daemon's: state_dir and the chat and room_agent components."""
        self.stopping = threading.Event()  # set at shutdown: a run in hand is stopped
        self._context = context
        self._sessions = sessions
        self._clock = clock
        self._more: set[str] = set()  # rooms whose last batch left lines unread
        self._broken: set[str] = set()  # damaged files already logged

    def notes(self, room_id: str) -> tuple[Note, ...]:
        """The room's notes; () when there are none or the file is damaged."""
        data = self._load(room_id)
        return () if data is None else data.notes

    def tick(self, room_id: str) -> None:
        """Run a cleanup for the room if one is due. Never raises for one bad room."""
        try:
            self._tick(room_id)
        except NotReady:
            pass  # not open yet
        except Exception:
            logger.exception("notes: room %s failed", room_id[:8])

    def _load(self, room_id: str) -> NotesData | None:
        try:
            return NotesStore(self._context.state_dir, room_id).load()
        except NotesBroken as error:
            if room_id not in self._broken:
                self._broken.add(room_id)
                logger.warning("notes: %s", error)
            return None

    def _facts(self, runner: Any) -> Facts | None:
        """The room's facts when we may post as its agent, else None."""
        if runner.state.broken:
            return None
        facts = runner.port.facts(runner.state, int(self._clock()))
        return facts if facts is not None and facts.can_post else None

    def _lines(self, room_id: str) -> list[Message]:
        """The chat thread and every stretch of the agent thread, cleared ones included."""
        chat = self._context.component("chat")
        thread, finished = chat.agent_stretches(room_id)
        return [
            *chat.thread(room_id, "chat").messages,
            *thread.messages,
            *(m for _, stretch in finished for m in stretch),
        ]

    def _due(self, room_id: str, data: NotesData, batch: Batch, own: str, mark: str | None) -> bool:
        """Whether the unread lines are worth a run now. `data.runs` holds only the last day."""
        now = int(self._clock())
        if not batch.lines or len(data.runs) >= MAX_RUNS_A_DAY:
            return False
        if data.runs and now - data.runs[-1] < GAP_S:
            return False
        replied = any(
            m.kind == "reply" and m.author == own and m.aseq > data.read.get(own, -1)
            for m in batch.lines
        )
        return replied or mark != data.mark or room_id in self._more or not data.runs

    def _tick(self, room_id: str) -> None:
        runner = self._context.component("room_agent").runner(room_id)
        facts = self._facts(runner)
        now = int(self._clock())
        # A PC whose agent is never used never spends anything.
        if facts is None or not any(
            r.at > now - USED_WITHIN_S for r in runner.state.rows().values()
        ):
            return
        data = self._load(room_id)
        if data is None:
            return
        data = replace(data, runs=tuple(min(t, now) for t in data.runs if t > now - DAY_S))
        lines = self._lines(room_id)
        batch = next_batch(lines, data.read)
        marks = [m for m in lines if m.kind in ("clear", "compact")]
        newest = max(marks, key=lambda m: (m.order_ts, m.order_n), default=None)
        mark = data.mark if newest is None else newest.hash
        if not self._due(room_id, data, batch, facts.own_key, mark):
            return
        self._clean(runner, replace(data, runs=(*data.runs, now)), batch, mark)

    def _clean(self, runner: Any, data: NotesData, batch: Batch, mark: str | None) -> None:
        """One run over `batch`; `data` already counts it. Nothing but the run time changes
        unless it finishes and we are still in the room."""
        room_id = runner.port.room_id
        store = NotesStore(self._context.state_dir, room_id)
        store.save(data)  # before the start, so the limits hold across a crash
        keys = [m.author for m in batch.lines] + [k for n in data.notes for k in n.sources]
        answer = self._run(room_id, prompt(data, batch, ids(keys)))
        facts = None if answer is None else self._facts(runner)
        if facts is None:
            return
        data = replace(apply(data, batch, answer, int(self._clock())), mark=mark)
        store.save(data)
        (self._more.add if batch.more else self._more.discard)(room_id)
        if effective_mode(facts.state, facts.own_key) == "full_trust":
            names = ids(k for n in data.notes for k in n.sources)
            write_file(runner.port.folder(), data.notes, names)

    def _run(self, room_id: str, text: str) -> str | None:
        """The model's answer to `text`, or None when the run didn't finish."""
        run_id = uuid.uuid4().hex
        # An empty folder of its own: the run has nothing to read.
        with TemporaryDirectory(ignore_cleanup_errors=True) as empty:
            spec = RunSpec(run_id, room_id, "own", text, RUN_MAX_S, Path(empty), POLICY, MODEL)
            try:
                run = self._sessions.start(spec)
                deadline = time.monotonic() + WAIT_MAX_S
                while run.state == "working" and time.monotonic() < deadline:
                    if self.stopping.wait(POLL_S):
                        break
                    run = self._sessions.result(room_id, run_id)
                if run.state == "done":
                    return run.text
            except SessionsError as error:
                logger.warning("notes: %s", error)
            try:
                self._sessions.stop(room_id, run_id)
            except SessionsError as error:
                logger.warning("notes: %s", error)
        return None
