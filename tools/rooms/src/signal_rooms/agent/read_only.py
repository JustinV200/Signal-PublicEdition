"""One read-only run over a few files, for another member or a small job (U24).

Part of agent/. It has no row: the run's own time limit bounds it, and this call stops it on any
way out that isn't an answer. The files go to a fresh folder that is removed afterwards.
"""

import logging
import shutil
import tempfile
import threading
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from signal_rooms.agent.port import NotReady, RoomPort
from signal_rooms.agent.rules import over_budget, refusal
from signal_rooms.agent.state import AgentState
from signal_rooms.sessions_cli import RunSpec, SessionsCli, SessionsError

logger = logging.getLogger(__name__)

MIN_S, MAX_S = 60, 1800
POLL_S = 2
STOP_TRIES = 3


class AgentUnavailable(RuntimeError):
    """The run couldn't be done."""


@dataclass(frozen=True)
class ReadOnlyRequest:
    """What to run: who it is for, what to do and the files to read (plain name -> text)."""

    asker: str
    instructions: str
    files: Mapping[str, str]
    stop: threading.Event
    timeout_s: int


def _check_names(files: Mapping[str, str]) -> None:
    for name in files:
        if name in ("", ".", "..") or any(c in name for c in "/\\:"):
            raise AgentUnavailable("a file name isn't a plain name")


def _admit(port: RoomPort, state: AgentState, asker: str) -> None:
    """Another member's run needs the same yes as an ask, and counts against the hour."""
    now = int(time.time())
    try:
        facts = port.facts(state, now)
    except NotReady as error:
        raise AgentUnavailable("the room isn't open") from error
    if facts is None:
        raise AgentUnavailable("this machine can't run for that room")
    if asker == facts.own_key:
        return
    words = refusal(facts, asker)
    if words is not None or over_budget(facts, asker):
        raise AgentUnavailable(words or "this machine is busy")
    if state.broken:
        raise AgentUnavailable("the room's agent file is damaged")
    state.spend(asker, now)


def _stop(sessions: SessionsCli, room: str, run: str) -> None:
    for _ in range(STOP_TRIES):
        try:
            sessions.stop(room, run)
            return
        except SessionsError as error:
            logger.warning("agent: couldn't stop a read-only run: %s", error)


def _poll(
    sessions: SessionsCli,
    spec: RunSpec,
    request: ReadOnlyRequest,
    monotonic: Callable[[], float],
) -> str:
    deadline = monotonic() + spec.max_s
    while not request.stop.wait(POLL_S):
        if monotonic() > deadline:
            raise AgentUnavailable("the run took too long")
        run = sessions.result(spec.room, spec.run)
        if run.state == "done":
            return run.text
        if run.state not in ("working", "asking"):
            raise AgentUnavailable(f"the run ended: {run.state}")
    raise AgentUnavailable("stopped")


def run_read_only(
    room: tuple[RoomPort, AgentState],
    sessions: SessionsCli,
    request: ReadOnlyRequest,
    monotonic: Callable[[], float] = time.monotonic,
) -> str:
    """The run's answer.

    Raises:
        AgentUnavailable: refused, over budget, stopped, timed out or failed.
    """
    port, state = room
    _check_names(request.files)
    _admit(port, state, request.asker)
    folder = Path(tempfile.mkdtemp(prefix="signal-rooms-read-"))
    spec = RunSpec(
        uuid.uuid4().hex,
        port.room_id,
        "read_only",
        request.instructions,
        min(MAX_S, max(MIN_S, request.timeout_s)),
        folder,
        model=port.model(),
        from_member=request.asker,
    )
    answered = False
    try:
        for name, text in request.files.items():
            (folder / name).write_text(text, encoding="utf-8")
        sessions.start(spec)
        text = _poll(sessions, spec, request, monotonic)
        answered = True
        return text
    except (SessionsError, OSError) as error:
        logger.warning("agent: a read-only run failed: %s", error)
        raise AgentUnavailable("the run couldn't be done") from error
    finally:
        if not answered:
            _stop(sessions, spec.room, spec.run)
        shutil.rmtree(folder, ignore_errors=True)
