"""A fake sessions daemon that behaves like the real `room-run` ops, on a clock the test moves.

Part of tests/fakes/agent_world. Records are durable across restarts, an id starts at most once,
a stop reserves an id that never started, and `full` or `paused` leave the id free.
"""

from dataclasses import dataclass, field

from signal_rooms.sessions_cli import Run, RunSpec, SessionsError, SessionsRefused

LIVE = ("working", "asking")
LANE_MAX = 4
ANSWER_CAP = 256 * 1024


@dataclass
class Record:
    """One run the daemon knows."""

    room: str
    lane: str
    state: str
    ends_at: float = 0.0
    text: str = ""
    end: str = "done"  # what its own timer makes of it
    answer: str = ""  # its text when done, if the test scripted one
    question: dict | None = None  # what it asks; it waits until answered
    got: object = "nothing"  # the answers it was given


@dataclass
class Faults:
    """What goes wrong next; the random test sets these, a named test sets one."""

    late_starts: int = 0  # the caller times out; the start arrives when `deliver` is called
    refuse_starts: int = 0
    raising: int = 0  # a launch that fails: the run is recorded as failed
    unreachable: int = 0  # any call raises without doing anything
    lost_answers: int = 0  # the call is carried out but the caller times out
    paused: bool = False
    occupied: int = 0  # live runs of other rooms in every lane
    big_answers: bool = False


@dataclass
class FakeSessions:
    """One PC's sessions daemon. `now` returns the true time."""

    now: object
    duration: float = 60.0
    records: dict[str, Record] = field(default_factory=dict)
    faults: Faults = field(default_factory=Faults)
    delayed: list[RunSpec] = field(default_factory=list)
    launches: list[RunSpec] = field(default_factory=list)  # every run that really began
    calls: list[tuple[str, str]] = field(default_factory=list)
    on_start: object = None  # the world checks each start call against the truth
    answer_with: object = None  # spec -> the run's answer
    ask_with: object = None  # spec -> the questions it asks first, or None
    cards: dict = field(default_factory=dict)  # question item hash -> the last poll's args
    picks: dict = field(default_factory=dict)  # ... -> what the owner picked (None: skip)
    polls: list[str] = field(default_factory=list)

    def _tick_time(self) -> None:
        """Runs whose time is up are done."""
        for run, record in self.records.items():
            if record.state == "working" and self.now() >= record.ends_at:
                record.state = record.end
                if record.state != "done":
                    continue
                record.text = record.answer or f"answer of {run}"
                if self.faults.big_answers:
                    record.text = (record.text + " ") * (ANSWER_CAP // 8)
                    record.text = record.text[:ANSWER_CAP]

    def _fault(self, name: str) -> bool:
        left = getattr(self.faults, name)
        if left:
            setattr(self.faults, name, left - 1)
        return bool(left)

    def _view(self, record: Record | None) -> Run:
        if record is None:
            return Run("unknown", "", None)
        return Run(record.state, record.text, None, record.question)

    def live(self) -> list[str]:
        """The ids of the runs that are alive now."""
        self._tick_time()
        return [run for run, record in self.records.items() if record.state in LIVE]

    def _launch(self, spec: RunSpec) -> Run:
        self._tick_time()
        known = self.records.get(spec.run)
        if known is not None and known.state not in ("full", "paused"):
            return self._view(known)
        in_lane = sum(r.state in LIVE and r.lane == spec.lane for r in self.records.values())
        if self.faults.paused:
            state = "paused"
        elif in_lane + self.faults.occupied >= LANE_MAX:
            state = "full"
        else:
            state = "failed" if self._fault("raising") else "working"
            self.launches.append(spec)
        record = Record(spec.room, spec.lane, state, self.now() + min(self.duration, spec.max_s))
        record.end = "done" if self.duration <= spec.max_s else "failed"
        if self.answer_with is not None:
            record.answer = self.answer_with(spec)
        asked = self.ask_with(spec) if self.ask_with is not None and state == "working" else None
        if asked is not None:
            record.state = "asking"
            record.question = {"q": f"q-{len(self.launches):08x}", "questions": asked}
        self.records[spec.run] = record
        # `start` never waits: full and paused show in a later `result`.
        return Run("working", "", None) if state in ("full", "paused") else self._view(record)

    def _gate(self) -> None:
        if self._fault("unreachable"):
            raise SessionsError("unreachable")

    def _reply(self, run: Run) -> Run:
        if self._fault("lost_answers"):
            raise SessionsError("timed out")
        return run

    def start(self, spec: RunSpec) -> Run:
        self.calls.append(("start", spec.run))
        self._gate()
        if self._fault("refuse_starts"):
            raise SessionsRefused("refused")
        if self.on_start is not None:
            self.on_start(spec)
        if self._fault("late_starts"):
            self.delayed.append(spec)
            raise SessionsError("timed out")
        return self._reply(self._launch(spec))

    def deliver(self) -> None:
        """The starts whose callers gave up now arrive."""
        while self.delayed:
            self._launch(self.delayed.pop(0))

    def result(self, room: str, run: str) -> Run:
        self.calls.append(("result", run))
        self._gate()
        self._tick_time()
        return self._reply(self._view(self.records.get(run)))

    def stop(self, room: str, run: str) -> Run:
        self.calls.append(("stop", run))
        self._gate()
        self._tick_time()
        record = self.records.get(run)
        if record is None:
            record = self.records[run] = Record(room, "", "stopped")
        elif record.state != "done" and record.state != "failed":
            record.state = "stopped"
        return self._reply(self._view(record))

    def restart(self) -> None:
        """A daemon restart ends its live runs."""
        self._tick_time()
        for record in self.records.values():
            if record.state in LIVE:
                record.state = "failed"

    def answer(self, room: str, run: str, question_id: str, answers: dict | None) -> bool:
        self.calls.append(("answer", run))
        record = self.records.get(run)
        if record is None or record.question is None or record.question["q"] != question_id:
            return False
        record.state, record.question, record.got = "working", None, answers
        record.ends_at = self.now() + self.duration
        return True

    def question(self, args: dict) -> tuple[str, dict | None]:
        key = args["key"]
        self.cards[key] = args
        self.polls.append(key)
        if key not in self.picks:
            return "open", None
        picked = self.picks[key]
        return ("skipped", None) if picked is None else ("answered", picked)

    def cost(self, room: str) -> tuple[float, float, int]:
        return 0.80, 0.43, 12
