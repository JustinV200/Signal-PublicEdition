"""Start, read and stop a room's run through the `sessions room-run` command.

Top level, used by agent/. It is the only way rooms makes an agent work for an ask, and it calls
nothing else of sessions. The arguments go on stdin, so no room text is ever on a command line.
The child inherits our environment, which is how a proof run points it at its own sessions daemon.
"""

import json
import logging
import os
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from signal_rooms.chat.agent import is_asked
from signal_rooms.paths import REPO_ROOT
from signal_rooms.programs import program

if TYPE_CHECKING:  # only for the annotation: agent/ imports this module
    from signal_rooms.agent.rules import RunPolicy

logger = logging.getLogger(__name__)

START_TIMEOUT_S = 45
CALL_TIMEOUT_S = 20
EXIT_REFUSED = 1
STATES = frozenset({"working", "asking", "done", "failed", "stopped", "unknown", "full", "paused"})
# What a proof must set so it can never drive the owner's real sessions daemon.
ISOLATION_ENV = ("SESSIONS_STATE_DIR", "SESSIONS_DAEMON_PORT")

Runner = Callable[[str, dict[str, Any], float], dict[str, Any]]


class SessionsError(RuntimeError):
    """The sessions tool couldn't be asked, or answered badly. Ask again with the same run id."""


class SessionsRefused(SessionsError):
    """It answered no (exit 1)."""


@dataclass(frozen=True)
class Run:
    """How a run stands, as sessions told it. `question` is set while it asks: {"q",
    "questions"} in a question item's shape; "questions" is None when it can't be passed on."""

    state: str
    text: str
    error: str | None
    question: dict | None = None


@dataclass(frozen=True)
class RunSpec:
    """One run to start. `policy` is None only for the read_only lane."""

    run: str
    room: str
    lane: str
    text: str
    max_s: int
    folder: Path
    policy: "RunPolicy | None" = None
    model: str | None = None
    from_member: str | None = None


@dataclass(frozen=True)
class ToolChoices:
    """What a room can pick from on this PC."""

    builtin: tuple[str, ...]
    servers: tuple[str, ...]


def _run(sub: str, args: dict[str, Any], timeout_s: float) -> dict[str, Any]:
    """One `room-run <sub>` call; the reply object.

    Raises:
        SessionsError: it couldn't be asked. SessionsRefused: it said no.
    """
    project = str(REPO_ROOT / "tools" / "sessions")
    command = ["run", "--project", project, "--frozen", "--no-sync"]
    command += ["sessions", "room-run", sub]
    try:
        done = subprocess.run(
            [program("uv"), *command],
            input=json.dumps(args).encode("utf-8"),
            capture_output=True,
            timeout=timeout_s,
            env={**os.environ, "PYTHONUTF8": "1"},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SessionsError(f"sessions room-run {sub} didn't run: {error}") from error
    if done.returncode != 0:
        # Its words may hold local paths: they go to our log only.
        logger.warning("sessions: %s", done.stderr.decode("utf-8", errors="replace").strip())
        kind = SessionsRefused if done.returncode == EXIT_REFUSED else SessionsError
        raise kind(f"sessions room-run {sub} exited with {done.returncode}")
    try:
        reply = json.loads(done.stdout.decode("utf-8"))
    except ValueError as error:
        raise SessionsError(f"sessions room-run {sub} didn't answer with JSON") from error
    if not isinstance(reply, dict):
        raise SessionsError(f"sessions room-run {sub} answered with the wrong shape")
    return reply


def _view(reply: dict[str, Any]) -> Run:
    """The run's view with every field checked."""
    state, text, error = reply.get("state"), reply.get("text"), reply.get("error")
    if (
        not isinstance(state, str)
        or state not in STATES
        or not isinstance(text, str)
        or not (error is None or isinstance(error, str))
    ):
        raise SessionsError("sessions answered a run with the wrong shape")
    question = _question(reply.get("question")) if state == "asking" else None
    return Run(state, text, error, question)


def _question(asked: object) -> dict | None:
    """A sessions question ({id, questions: [{.., options: [{label}], multi_select}]}) in the
    item's shape. When it breaks an item's limits, "questions" is None, with a warning, so it can
    be skipped; None when it has no id to skip it by."""
    if asked is None:
        return None
    try:
        questions = [_one_question(entry) for entry in asked["questions"]]
        if is_asked(asked["id"], questions):
            return {"q": asked["id"], "questions": questions}
    except (KeyError, TypeError, ValueError):
        pass
    logger.warning("sessions: a run's question can't be passed on")
    q = asked.get("id") if isinstance(asked, dict) else None
    return {"q": q, "questions": None} if isinstance(q, str) else None


def _one_question(entry: dict) -> dict:
    labels = [option["label"] for option in entry["options"]]
    recommended = entry["recommended"]
    return {
        "question": entry["question"],
        "header": entry["header"],
        "options": labels,
        "multi": entry["multi_select"],
        "recommended": None if recommended is None else labels.index(recommended),
    }


def _start_args(spec: RunSpec) -> dict[str, Any]:
    """`spec` as the op takes it: sessions refuses an argument its lane doesn't take. A request
    runs in a fresh folder of sessions' own with only the sender's key and our picks or full
    auto, so it takes no folder or mode."""
    is_request = spec.lane == "request"
    args: dict[str, Any] = {
        "run": spec.run,
        "room": spec.room,
        "lane": spec.lane,
        "text": spec.text,
        "max_s": spec.max_s,
    }
    if not is_request:
        args["folder"] = str(spec.folder)
    if spec.model is not None:
        args["model"] = spec.model
    if spec.from_member is not None:
        args["from_member"] = spec.from_member
    if spec.policy is not None:
        if not is_request:
            args["mode"] = spec.policy.mode
        if spec.policy.picks:
            args["picks"] = list(spec.policy.picks)
        if spec.policy.full_auto:
            args["full_auto"] = True
    return args


class SessionsCli:
    """The `room-run` calls."""

    def __init__(self, test_signing: bool, run: Runner = _run) -> None:
        """With `test_signing` on, every call needs the isolation variables set."""
        self._test_signing = test_signing
        self._runner = run

    def _call(self, sub: str, args: dict[str, Any], timeout_s: float) -> dict[str, Any]:
        if self._test_signing and not all(os.environ.get(name) for name in ISOLATION_ENV):
            raise SessionsError("a test install has no sessions daemon of its own")
        return self._runner(sub, args, timeout_s)

    def start(self, spec: RunSpec) -> Run:
        """Start the run `spec.run`; a known id starts nothing."""
        return _view(self._call("start", _start_args(spec), START_TIMEOUT_S))

    def result(self, room: str, run: str) -> Run:
        """How the run stands."""
        return _view(self._call("result", {"run": run, "room": room}, CALL_TIMEOUT_S))

    def stop(self, room: str, run: str) -> Run:
        """Stop the run, or make sure an unstarted id never starts."""
        return _view(self._call("stop", {"run": run, "room": room}, CALL_TIMEOUT_S))

    def answer(self, room: str, run: str, question_id: str, answers: dict | None) -> bool:
        """Give the run's question its answer (None: skipped); False when it no longer waits."""
        args = {"room": room, "run": run, "question": question_id}
        if answers is not None:
            args["answers"] = answers
        return self._call("answer", args, CALL_TIMEOUT_S).get("ok") is True

    def question(self, args: dict[str, Any]) -> tuple[str, dict | None]:
        """Show this owner a question, or look how it stands: (state, answers). The state is
        open, answered (with answers) or skipped. `args` are the `question` op's."""
        reply = self._call("question", args, START_TIMEOUT_S)  # may start the daemon
        state, answers = reply.get("state"), reply.get("answers")
        if state not in ("open", "answered", "skipped") or (state == "answered") != isinstance(
            answers, dict
        ):
            raise SessionsError("sessions answered a question with the wrong shape")
        return state, answers

    def cost(self, room: str) -> tuple[float, float, int]:
        """What the room's runs cost here: (own_usd, others_usd, runs)."""
        reply = self._call("cost", {"room": room}, CALL_TIMEOUT_S)
        values = [reply.get(key) for key in ("own_usd", "others_usd", "runs")]
        if not all(type(value) in (int, float) and value >= 0 for value in values):
            raise SessionsError("sessions answered the cost with the wrong shape")
        return values[0], values[1], int(values[2])

    def tools(self) -> ToolChoices:
        """The tools a room can pick from."""
        reply = self._call("tools", {}, CALL_TIMEOUT_S)
        builtin, servers = reply.get("builtin"), reply.get("servers")
        for names in (builtin, servers):
            if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
                raise SessionsError("sessions answered the tools with the wrong shape")
        return ToolChoices(tuple(builtin), tuple(servers))
