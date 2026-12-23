"""One room's tick: move the runs along, take new asks, start the next ones.

Part of agent/. It sees the room only through a `RoomPort` and sessions only through its
`room-run` calls. Rooms picks the run id and saves it before it says "start", so after a timeout
or a crash it asks again with the same id and a run can never happen twice.
"""

import logging
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import replace

from signal_rooms.agent.build import build
from signal_rooms.agent.port import NotReady, RoomPort
from signal_rooms.agent.prompt import RunText
from signal_rooms.agent.questions import relay
from signal_rooms.agent.requests import FAILED, Asking, final_id, split
from signal_rooms.agent.rules import (
    UNANSWERED_S,
    Facts,
    is_fresh,
    lane_of,
    max_s,
    no_room,
    refusal,
    run_policy,
)
from signal_rooms.agent.state import AgentState, Row
from signal_rooms.chat import ChatError, Message, agent_parts, over, reply_fields
from signal_rooms.content import ItemError
from signal_rooms.log.rules import MODE_LEVELS
from signal_rooms.sessions_cli import RunSpec, SessionsCli, SessionsError, SessionsRefused

logger = logging.getLogger(__name__)

STOPPED = "This run was stopped."
PAUSED = "The room agent can't run on this machine right now."
TOO_LATE = "This ask waited too long. Ask again."
UNREACHABLE = "Couldn't reach the sessions tool."
REFUSED = "The sessions tool refused the run."

POLL_S = 3  # at most this often per row
WAIT_LIMIT_S = 7200
MAX_REFUSED = 5  # start refusals in a row before the ask is given up
_ALIVE = ("working", "asking")


class RoomRunner:
    """Runs the asks of one room. One tick at a time."""

    def __init__(
        self,
        port: RoomPort,
        state: AgentState,
        sessions: SessionsCli,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self.port = port
        self.state = state
        self.asking: set[str] = set()  # asks whose run is waiting on a person
        self._sessions = sessions
        self._clock = clock
        self._monotonic = monotonic
        self._lock = threading.Lock()
        self._polled: dict[str, float] = {}
        self._refused: dict[str, int] = {}
        self.retired = False  # the room was forgotten
        self._stopped: set[str] = set()  # asks their asker stopped, as of this tick
        self._requests = Asking(port, sessions, self.asking)

    def tick(self) -> None:
        """One pass. A damaged agent file does nothing at all."""
        with self._lock:
            if self.state.broken:
                return
            now = int(self._clock())
            self.state.clamp(now)
            try:
                facts = self.port.facts(self.state, now)
            except NotReady:  # can't judge yet: a finished answer waits, a run keeps its max_s
                return
            thread = () if facts is None else self.port.agent_thread()
            asks = {m.hash: m for m in thread if m.kind == "ask"}
            self._stopped = {m.ask for m in thread if m.kind == "stop"}
            self._move(facts, asks, now)
            if facts is not None:
                self._take(facts, thread)
            self._start(facts, asks, now)

    def retire(self) -> None:
        """The room was forgotten: stop its runs, then never touch its agent file again."""
        self.retired = True
        with self._lock:  # after any tick in hand
            for row in self.state.rows().values():
                if row.state == "done":
                    continue
                for run in (row.run, final_id(row.run)):  # the second run follows help
                    try:
                        self._sessions.stop(self.port.room_id, run)
                    except SessionsError as error:
                        logger.warning("agent: couldn't stop a forgotten room's run: %s", error)
            self.state.retire()

    def _due(self, ask: str) -> bool:
        """Whether this row may be polled again, and if so count this as the poll."""
        if self._monotonic() - self._polled.get(ask, float("-inf")) < POLL_S:
            return False
        self._polled[ask] = self._monotonic()
        return True

    def _guarded(self, ask: str, step: Callable[[], None]) -> None:
        """Run one row's step; a failure leaves the row for the next poll."""
        try:
            step()
        except SessionsRefused as error:
            logger.warning("agent: ask %s: %s", ask[:8], error)
            self.state.note(error=REFUSED)
        except SessionsError as error:
            logger.warning("agent: ask %s: %s", ask[:8], error)
            self.state.note(error=UNREACHABLE)
        except (ItemError, ChatError, OSError) as error:
            logger.warning("agent: ask %s: can't answer yet: %s", ask[:8], error)

    def _move(self, facts: Facts | None, asks: Mapping[str, Message], now: int) -> None:
        for ask, row in self.state.rows().items():
            if row.state in ("running", "stopping") and self._due(ask):
                self._guarded(ask, lambda a=ask, r=row: self._move_row(facts, asks, a, r, now))

    def _should_end(
        self, facts: Facts | None, asks: Mapping[str, Message], ask: str, row: Row
    ) -> bool:
        """Kick, Clear, consent off, a mode or pick change or the asker's stop."""
        if refusal(facts, row.asker) is not None or ask not in asks or ask in self._stopped:
            return True
        return run_policy(facts, row.asker).to_json() != row.policy

    def _move_row(
        self, facts: Facts | None, asks: Mapping[str, Message], ask: str, row: Row, now: int
    ) -> None:
        if row.state == "running" and self._should_end(facts, asks, ask, row):
            self.state.set(ask, state="stopping")
            row = self.state.rows()[ask]
        if row.state == "stopping":
            self._end(facts, asks, ask, STOPPED)
            return
        run = self._sessions.result(self.port.room_id, row.run)
        self.state.note(error="")
        self.asking.discard(ask)
        if run.state == "asking":
            self.asking.add(ask)
            relay(self.port, self._sessions, ask, row.run, run)
        elif run.state == "done":
            self._done(facts, asks, ask, run.text, now)
        elif run.state in ("failed", "stopped"):
            self._answer(facts, asks, ask, [FAILED])
        elif run.state == "paused":
            self._end(facts, asks, ask, PAUSED)
        elif run.state == "full":
            self.state.set(ask, state="waiting", policy=None)
        elif run.state == "unknown":
            self._again(facts, asks, ask, now)

    def _done(
        self, facts: Facts, asks: Mapping[str, Message], ask: str, text: str, now: int
    ) -> None:
        """The first run finished: answer, or see its requests for help through first."""
        row = self.state.rows()[ask]
        trusted = MODE_LEVELS[run_policy(facts, row.asker).mode] >= MODE_LEVELS["secure"]
        if not trusted or not split(text, {}, "")[1]:
            self._answer(facts, asks, ask, agent_parts(text))
        elif now - row.at >= UNANSWERED_S:
            self.state.set(ask, state="stopping")
        else:
            parts = self._requests.step(facts, asks[ask], row, text)
            if parts is not None:
                self._answer(facts, asks, ask, parts)

    def _again(self, facts: Facts | None, asks: Mapping[str, Message], ask: str, now: int) -> None:
        """Sessions doesn't know the id: start it again, unless the ask is old enough that the
        record may only have been forgotten."""
        row = self.state.rows()[ask]
        if now - row.at >= UNANSWERED_S:
            self.state.set(ask, state="stopping")
            return
        self._build_and_launch(facts, asks, ask)

    def _build_and_launch(self, facts: Facts, asks: Mapping[str, Message], ask: str) -> None:
        built = build(self.port, facts, asks[ask])
        if isinstance(built, str):
            self._end(facts, asks, ask, built)
        else:
            self._launch(facts, ask, built)

    def _end(self, facts: Facts | None, asks: Mapping[str, Message], ask: str, words: str) -> None:
        """Stop the run id (and its second run's), then answer with what it finished with, else
        `words`.

        Also for an id we believe never started: a `start` whose caller gave up can still
        arrive, and `full` or `paused` leave the id free for it. After a stop it never starts.
        """
        row = self.state.rows()[ask]
        run = self._sessions.stop(self.port.room_id, row.run)
        self.state.note(error="")
        if run.state == "done" and split(run.text, {}, "")[1]:  # it went on to a second run
            run = self._sessions.stop(self.port.room_id, final_id(row.run))
        if run.state not in _ALIVE:
            text = split(run.text, {}, "")[0]
            parts = agent_parts(text) if run.state == "done" else [words]
            self._answer(facts, asks, ask, parts)

    def _launch(self, facts: Facts, ask: str, built: RunText) -> None:
        """Save the row as running, then ask sessions to start its id."""
        row = self.state.rows()[ask]
        policy, lane = run_policy(facts, row.asker), lane_of(facts, row.asker)
        spec = RunSpec(
            row.run,
            self.port.room_id,
            lane,
            built.text,
            max_s(lane),
            self.port.folder(),
            policy,
            self.port.model(),
        )
        self.state.set(ask, state="running", policy=policy.to_json())
        self.state.note(thread_pct=built.thread_pct)
        self._polled[ask] = self._monotonic()
        try:
            self._sessions.start(spec)
        except SessionsRefused:
            self._refused[ask] = self._refused.get(ask, 0) + 1
            if self._refused[ask] >= MAX_REFUSED:
                # The stop makes sure the id can never start.
                self.state.set(ask, state="stopping")
            raise
        self._refused.pop(ask, None)
        self.state.note(error="")

    def _answer(
        self, facts: Facts | None, asks: Mapping[str, Message], ask: str, parts: list[str]
    ) -> None:
        """Post what isn't posted yet, if the room still wants it, then close the row."""
        asker = self.state.rows()[ask].asker
        if facts is not None and facts.can_post and ask in asks and asker in facts.state.members:
            # Fixed words are one part, so they never follow part of an answer.
            for part in parts[self.port.replies(ask) :]:
                self.port.post("agent", reply_fields(part, ask, asker))
        self.state.set(ask, state="done")
        self.asking.discard(ask)

    def _take(self, facts: Facts, thread: tuple[Message, ...]) -> None:
        """Take each new, fresh ask naming us that the rules allow."""
        ended = over(thread)
        for message in thread:
            if message.kind != "ask" or message.runner != facts.own_key:
                continue
            if message.hash in self.state.rows() or message.hash in ended:
                continue
            if not is_fresh(message.ts, facts.now):
                continue
            seen = replace(facts, unfinished=self.state.unfinished(), spent=self.state.spent())
            if refusal(seen, message.author) or no_room(seen, message.author):
                continue
            spend = message.author != facts.own_key
            self.state.take(message.hash, message.author, facts.now, spend)

    def _start(self, facts: Facts | None, asks: Mapping[str, Message], now: int) -> None:
        """One run per lane: the oldest waiting row of each free lane."""
        busy = {
            lane_of(facts, row.asker)
            for row in self.state.rows().values()
            if facts is not None and row.state in ("running", "stopping")
        }
        for ask, row in self.state.rows().items():
            if row.state != "waiting":
                continue
            lane = None if facts is None else lane_of(facts, row.asker)
            if lane in busy and ask not in self._stopped:  # a stop doesn't wait for the lane
                continue
            self._guarded(ask, lambda a=ask, r=row: self._start_row(facts, asks, a, r, now))
            if self.state.rows()[ask].state == "running":
                busy.add(lane)

    def _start_row(
        self, facts: Facts | None, asks: Mapping[str, Message], ask: str, row: Row, now: int
    ) -> None:
        if refusal(facts, row.asker) is not None or ask not in asks or ask in self._stopped:
            self._end(facts, asks, ask, STOPPED)
        elif now - row.at > WAIT_LIMIT_S:
            self._end(facts, asks, ask, TOO_LATE)
        else:
            self._build_and_launch(facts, asks, ask)
