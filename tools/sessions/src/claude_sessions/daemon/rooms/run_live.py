"""LiveRun: what RoomRuns holds in memory about one run, and what its agent's events mean.

Part of daemon/rooms. A run is live from its start call until its processes are confirmed
dead and its outcome is on disk. It is over when its own turn ends: idle is done, error or
stopped is failed. While its agent waits for an answer the timer stands still.
"""

import asyncio
from collections import OrderedDict
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from claude_sessions.agents import AgentSession
from claude_sessions.daemon.rooms.run_spec import (
    ASKING,
    DONE,
    FAILED,
    INTERRUPTED_WORDS,
    LANES,
    MAX_PAUSED_S,
    WORKING,
    RunSpec,
)
from claude_sessions.daemon.session import ManagedSession

# The answer is kept up to this size, so it always fits a reply line.
MAX_ANSWER_BYTES = 100_000
CUT_NOTE = "\n[The answer was cut: it was too long.]"
# Refused starts remembered, so `result` can say why.
MAX_REFUSED = 256


def view(state: str, text: str = "", error: str | None = None) -> dict[str, Any]:
    """A run as its callers see it."""
    return {"state": state, "text": text, "error": error}


@dataclass
class LiveRun:
    """One run between its start call and its release.

    Attributes:
        spec: What was asked for.
        reserved_at: When the start call came, on the monotonic clock.
        session: Its managed session, once launched.
        agent: The agent session behind it, kept to confirm that nothing is left.
        is_launched: It holds a place in its lane.
        is_stopping: A stop was accepted and its processes aren't confirmed dead yet.
        is_dead: Nothing it started is alive.
        is_saved: The outcome is on disk.
        outcome: How it ended, once it did.
        refusal: Why nothing was launched.
    """

    spec: RunSpec
    reserved_at: float
    session: ManagedSession | None = None
    agent: AgentSession | None = None
    is_launched: bool = False
    is_stopping: bool = False
    is_dead: bool = False
    is_saved: bool = False
    text: str = ""
    outcome: dict[str, Any] | None = None
    refusal: str | None = None
    paused_s: float = 0.0
    asking_since: float | None = None
    question: dict[str, Any] | None = None
    killing: "asyncio.Task[None] | None" = None
    settled: asyncio.Event = field(default_factory=asyncio.Event)

    def deadline(self, now: float) -> float:
        """When it runs out of time: max_s from the reservation, plus the capped waits."""
        waiting = now - self.asking_since if self.asking_since is not None else 0.0
        return self.reserved_at + self.spec.max_s + min(MAX_PAUSED_S, self.paused_s + waiting)

    def pause_left(self, now: float) -> float:
        """Seconds of the capped waiting time still unused."""
        waiting = now - self.asking_since if self.asking_since is not None else 0.0
        return MAX_PAUSED_S - self.paused_s - waiting

    def current(self) -> dict[str, Any]:
        """Its outcome, or that it is working or asking."""
        if self.outcome is not None:
            return dict(self.outcome)
        if self.asking_since is None:
            return view(WORKING, self.text)
        return view(ASKING, self.text) | {"question": self.question}

    def observe(self, event: dict[str, Any], now: float) -> tuple[str, str | None] | None:
        """Fold one of its agent's events in.

        Returns:
            (state, error) when the event ended the run's turn, else None.
        """
        if event["type"] == "message" and not event.get("interrupted"):
            self.text = event["text"]  # The last whole message is the answer.
        elif event["type"] in ("question", "room_question"):
            self.question = {"id": event["id"], "questions": event["questions"]}
        elif event["type"] in ("question_resolved", "room_question_resolved"):
            # Only its end clears it: an approval can move the state while it still waits.
            if self.question is not None and self.question["id"] == event["id"]:
                self.question = None
        elif event["type"] == "state":
            return self._observe_state(event, now)
        return None

    def _observe_state(self, event: dict[str, Any], now: float) -> tuple[str, str | None] | None:
        """Start or stop the paused timer, and say whether the turn ended."""
        state = event["state"]
        if state == ASKING:
            self.asking_since = now if self.asking_since is None else self.asking_since
            return None
        if self.asking_since is not None:
            self.paused_s += now - self.asking_since
            self.asking_since = None
        if state == "idle":
            return DONE, None
        if state == "stopped":
            return FAILED, INTERRUPTED_WORDS
        if state == "error":
            return FAILED, event.get("error") or state
        return None


def cut_answer(text: str) -> str:
    """text within MAX_ANSWER_BYTES, with a note when it was cut."""
    data = text.encode("utf-8", "replace")
    if len(data) <= MAX_ANSWER_BYTES:
        return text
    kept = data[: MAX_ANSWER_BYTES - len(CUT_NOTE.encode())]
    return kept.decode("utf-8", "ignore") + CUT_NOTE


def is_lane_full(lives: Iterable[LiveRun], spec: RunSpec, checking: Iterable[RunSpec] = ()) -> bool:
    """Whether spec's lane, or its room's share of it, has no place left.

    Args:
        lives: The live runs; the launched ones hold places.
        spec: The run that wants one.
        checking: Runs not launched yet that are counted as holding one too.
    """
    lane = LANES[spec.lane]
    held = [
        live.spec.policy.room
        for live in lives
        if live.is_launched and not live.is_dead and live.spec.lane == spec.lane
    ]
    held += [other.policy.room for other in checking if other.lane == spec.lane]
    if len(held) >= lane.max_live:
        return True
    return lane.max_per_room is not None and held.count(spec.policy.room) >= lane.max_per_room


class Refusals:
    """Full and paused starts, which leave the id free: why, for the room that asked."""

    def __init__(self) -> None:
        self._by_run: OrderedDict[str, tuple[str, dict[str, Any]]] = OrderedDict()

    def add(self, run: str, room: str, seen: dict[str, Any]) -> None:
        """Remember one (the oldest is dropped past MAX_REFUSED)."""
        self._by_run[run] = (room, seen)
        while len(self._by_run) > MAX_REFUSED:
            self._by_run.popitem(last=False)

    def get(self, room: str, run: str) -> dict[str, Any] | None:
        """The view of this room's refused start, or None."""
        kept = self._by_run.get(run)
        return dict(kept[1]) if kept is not None and kept[0] == room else None

    def is_of_another_room(self, room: str, run: str) -> bool:
        """Whether another room was refused this id."""
        return run in self._by_run and self._by_run[run][0] != room

    def forget(self, run: str) -> None:
        """Drop it: the id is being started again, or stopped."""
        self._by_run.pop(run, None)
