"""The helper's side: run what other members' agents ask of this PC, with only what we shared.

Part of agent/requests/. Nothing runs unless this owner turned on picks or room full auto, and a
run gets exactly that. Who asks is the key that signed the request. A run's id comes from the
item's hash and sessions never starts an id twice; the help item closes the request for good.
Memory holds only the live runs: after a restart sessions is asked about each pending request
first, and a run whose permissions we no longer know is stopped.
"""

import hashlib
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from signal_rooms.agent.port import NotReady, RoomPort
from signal_rooms.agent.rules import Facts, RunPolicy, is_fresh
from signal_rooms.agent.state import AgentState
from signal_rooms.chat import CUT_NOTE, ChatError, Message, agent_parts, help_fields, over
from signal_rooms.content import ItemError
from signal_rooms.log.rules import MODE_LEVELS, effective_mode
from signal_rooms.sessions_cli import RunSpec, SessionsCli, SessionsError, SessionsRefused

logger = logging.getLogger(__name__)

NOT_SHARED = "This member hasn't shared any tools in this room."
WAITED = "This request waited too long."
TOO_MANY = "Too many requests."
UNFINISHED = "This member's machine couldn't finish the request."
RUN_S = 600
PER_HOUR = 12  # requests from one sender
POLL_S = 3
ASKING_MAX_S = 300  # how long a run may wait for this owner to answer it
MAX_REFUSED = 5  # start refusals before a request is given up
_ALIVE = ("working", "asking")


def help_id(room: str, request: str) -> str:
    """The run id of the request item `request`: the same after any restart."""
    return hashlib.sha256(f"request:{room}:{request}".encode()).hexdigest()[:32]


@dataclass
class _Live:
    """A run in hand. `policy` is what it was started with; `words` is what a stop posts."""

    run: str
    policy: RunPolicy | None = None
    stopping: bool = False
    words: str = UNFINISHED
    polled: float = float("-inf")
    asking_since: float | None = None
    refused: int = 0


@dataclass(frozen=True)
class _View:
    """What one tick reads of the agent thread."""

    asks: dict[str, Message]
    requests: dict[str, Message]  # to us
    helped: set[str]
    ended: set[str]  # asks with a reply or a stop


def _view(thread: tuple[Message, ...], own: str) -> _View:
    return _View(
        {m.hash: m for m in thread if m.kind == "ask"},
        {m.hash: m for m in thread if m.kind == "request" and m.runner == own},
        {m.request for m in thread if m.kind == "help"},
        over(thread),
    )


def _wanted(facts: Facts, view: _View, request: Message) -> bool:
    """Whether the request still counts and we may answer it: otherwise it is ignored."""
    asker = view.asks[request.ask].author
    trusted = all(
        MODE_LEVELS.get(effective_mode(facts.state, key), 0) >= MODE_LEVELS["secure"]
        for key in (request.author, asker, facts.own_key)
    )
    return facts.can_post and trusted and request.ask not in view.ended


def _policy(facts: Facts) -> RunPolicy | None:
    """Exactly this owner's full auto or picks; None when they shared nothing."""
    access = facts.access
    if access.room_full_auto:
        return RunPolicy("secure", (), True)
    return RunPolicy("secure", access.tool_picks, False) if access.tool_picks else None


def _too_many(view: _View, request: Message) -> bool:
    """Whether this sender asked us too often in the hour up to this request."""
    earlier = [
        m
        for m in view.requests.values()
        if m.author == request.author
        and request.ts - 3600 < m.ts
        and (m.ts, m.aseq) <= (request.ts, request.aseq)
    ]
    return len(earlier) > PER_HOUR


class Helper:
    """Runs what other members' agents ask of this PC, in one room."""

    def __init__(
        self,
        port: RoomPort,
        state: AgentState,
        sessions: SessionsCli,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._port = port
        self._state = state
        self._sessions = sessions
        self._clock = clock
        self._monotonic = monotonic
        self._lock = threading.Lock()
        self._live: dict[str, _Live] = {}  # request hash -> run
        self._retired = False

    def busy(self) -> bool:
        """Whether a run is in hand."""
        return bool(self._live)

    def retire(self) -> None:
        """The room was forgotten: stop every run, and start none again."""
        self._retired = True
        self.tick(None)

    def tick(self, facts: Facts | None) -> None:
        """One pass. `facts` None means the room is gone for us: every run is stopped."""
        with self._lock:
            if facts is None:
                for request in list(self._live):
                    self._guarded(request, lambda r=request: self._stop(r, None, None))
                return
            if self._retired:
                return
            self._stop_unwanted(facts, _view(self._port.agent_thread(), facts.own_key))
            # Read again: a stop may just have posted a request's help.
            view = _view(self._port.agent_thread(), facts.own_key)
            for hash_, request in view.requests.items():
                if hash_ in view.helped or not _wanted(facts, view, request):
                    continue
                live = self._live.get(hash_)
                if live is None:
                    self._guarded(hash_, lambda f=facts, v=view, r=request: self._new(f, v, r))
                elif not live.stopping:
                    self._guarded(hash_, lambda v=view, r=request: self._poll(v, r))

    def _guarded(self, request: str, step: Callable[[], None]) -> None:
        """Run one request's step; a failure leaves it for the next tick."""
        try:
            step()
        except (SessionsError, ItemError, ChatError, OSError) as error:
            logger.warning("agent: request %s: %s", request[:8], error)

    def _stop_unwanted(self, facts: Facts, view: _View) -> None:
        """Stop, before anything else, each run that should no longer go on."""
        for hash_, live in list(self._live.items()):
            request = view.requests.get(hash_)
            if (
                live.stopping
                or request is None
                or hash_ in view.helped
                or not _wanted(facts, view, request)
                or _policy(facts) != live.policy
            ):
                self._guarded(hash_, lambda h=hash_: self._stop(h, facts, view))

    def _stop(self, request: str, facts: Facts | None, view: _View | None) -> None:
        """Stop the run id (also one that never started), then say so if it still counts."""
        live = self._live[request]
        live.stopping = True
        if self._sessions.stop(self._port.room_id, live.run).state in _ALIVE:
            return
        del self._live[request]
        item = None if view is None else view.requests.get(request)
        if item is not None and request not in view.helped and _wanted(facts, view, item):
            self._post(request, live.words)

    def _post(self, request: str, text: str) -> None:
        self._port.post("agent", help_fields(request, text))

    def _finish(self, request: str, state: str, text: str) -> None:
        """Post what an ended run made of the request."""
        self._live.pop(request, None)
        if state == "done":
            parts = agent_parts(text)
            self._post(request, parts[0] if len(parts) == 1 else parts[0] + CUT_NOTE)
        else:
            self._post(request, UNFINISHED)

    def _new(self, facts: Facts, view: _View, request: Message) -> None:
        """A request nothing in memory is running: see what sessions knows of it first."""
        run = help_id(self._port.room_id, request.hash)
        found = self._sessions.result(self._port.room_id, run)
        if found.state == "done" and _policy(facts) is None:  # sharing was switched off since
            self._finish(request.hash, "stopped", "")
        elif found.state in ("done", "failed", "stopped"):
            self._finish(request.hash, found.state, found.text)
        elif found.state in ("unknown", "full"):
            self._start(view, request)
        else:  # alive or paused from before a restart: we no longer know what it may do
            self._live[request.hash] = _Live(run)
            self._stop(request.hash, facts, view)

    def _start(self, view: _View, request: Message) -> None:
        """Check everything again against fresh choices, then start the run or refuse."""
        try:
            facts = self._port.facts(self._state, int(self._clock()))
        except NotReady:
            return
        if facts is None or not _wanted(facts, view, request):
            return
        run = help_id(self._port.room_id, request.hash)
        live = self._live.setdefault(request.hash, _Live(run))
        policy = _policy(facts)
        words = None
        if policy is None:
            words = NOT_SHARED
        elif not is_fresh(request.ts, facts.now):
            words = WAITED
        elif _too_many(view, request):
            words = TOO_MANY
        if words is not None:
            live.words = words
            self._stop(request.hash, facts, view)
            return
        live.policy, live.polled = policy, self._monotonic()
        spec = RunSpec(
            run,
            self._port.room_id,
            "request",
            request.text,
            RUN_S,
            self._port.folder(),
            policy,
            from_member=request.author,
        )
        try:
            self._sessions.start(spec)
        except SessionsRefused:
            live.refused += 1
            live.stopping = live.refused >= MAX_REFUSED
            raise

    def _poll(self, view: _View, request: Message) -> None:
        live = self._live[request.hash]
        if self._monotonic() - live.polled < POLL_S:
            return
        live.polled = self._monotonic()
        found = self._sessions.result(self._port.room_id, live.run)
        if found.state == "asking":
            live.asking_since = live.asking_since or self._monotonic()
            live.stopping = self._monotonic() - live.asking_since > ASKING_MAX_S
            return
        live.asking_since = None
        if found.state in ("done", "failed", "stopped"):
            self._finish(request.hash, found.state, found.text)
        elif found.state == "paused":
            live.stopping = True
        elif found.state in ("unknown", "full"):
            self._start(view, request)
