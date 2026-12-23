"""The sessions CLI wrapper: bad answers, proof isolation and only `room-run`."""

import ast
import json
import subprocess
from pathlib import Path

import pytest

from signal_rooms import sessions_cli
from signal_rooms.agent.rules import RunPolicy
from signal_rooms.paths import REPO_ROOT
from signal_rooms.sessions_cli import RunSpec, SessionsCli, SessionsError, SessionsRefused

ROOM, RUN = "ab" * 32, "cd" * 16


def answers(monkeypatch, code=0, out=b"", error=None):
    commands = []

    def run(command, **kwargs):
        commands.append(command)
        if error:
            raise error
        return subprocess.CompletedProcess(command, code, out, b"C:/secret")

    monkeypatch.setattr(subprocess, "run", run)
    return commands


@pytest.mark.parametrize(
    ("kwargs", "refused"),
    [
        ({"out": b"not json"}, False),
        ({"out": b'{"state": "odd", "text": "", "error": null}'}, False),
        ({"code": 1}, True),
        ({"code": 2}, False),
        ({"error": subprocess.TimeoutExpired("x", 1)}, False),
    ],
)
def test_bad_answers_are_refused(monkeypatch, kwargs, refused):
    answers(monkeypatch, **kwargs)
    with pytest.raises(SessionsError) as raised:
        SessionsCli(False).result(ROOM, RUN)
    assert isinstance(raised.value, SessionsRefused) is refused


@pytest.mark.parametrize(("options", "passed_on"), [(2, True), (11, False)])
def test_a_question_over_the_limits_keeps_its_id(monkeypatch, options, passed_on):
    asked = {"question": "which?", "header": "", "multi_select": False, "recommended": None}
    asked["options"] = [{"label": str(n)} for n in range(options)]
    reply = {"state": "asking", "text": "", "error": None}
    reply["question"] = {"id": "q-00000001", "questions": [asked]}
    answers(monkeypatch, out=json.dumps(reply).encode())
    question = SessionsCli(False).result(ROOM, RUN).question
    assert question["q"] == "q-00000001"
    assert (question["questions"] is not None) is passed_on


def test_a_proof_never_uses_the_real_daemon(monkeypatch):
    commands = answers(monkeypatch)
    for name in sessions_cli.ISOLATION_ENV:
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(SessionsError):
        SessionsCli(True).stop(ROOM, RUN)
    assert commands == []


def test_only_room_run_commands(monkeypatch):
    commands = answers(
        monkeypatch,
        out=b'{"state": "done", "text": "", "error": null, "builtin": [], "servers": []}',
    )
    cli = SessionsCli(False)
    cli.start(RunSpec(RUN, ROOM, "own", "hi", 60, Path("C:/room")))
    cli.result(ROOM, RUN)
    cli.stop(ROOM, RUN)
    cli.tools()
    assert [c[-3:-1] for c in commands] == [["sessions", "room-run"]] * 4
    assert [c[-1] for c in commands] == ["start", "result", "stop", "tools"]


@pytest.mark.parametrize(
    "policy", [RunPolicy("secure", ("Write",), False), RunPolicy("secure", (), True)]
)
def test_a_request_start_fits_sessions_own_arguments(policy):
    """Read from sessions' source, which this project can't import."""
    source = REPO_ROOT / "tools/sessions/src/claude_sessions/ipc/ops/room_run_args.py"
    lanes = next(
        ast.literal_eval(node.value)
        for node in ast.parse(source.read_text(encoding="utf-8")).body
        if isinstance(node, ast.Assign) and node.targets[0].id == "LANE_ARGS"
    )
    spec = RunSpec(RUN, ROOM, "request", "job", 600, Path("C:/room"), policy, from_member=ROOM)
    given = set(sessions_cli._start_args(spec)) - {"run", "room", "lane", "text", "max_s"}
    needed, optional = lanes["request"]
    assert set(needed) <= given <= {*needed, *optional}
    assert len(given & {"picks", "full_auto"}) == 1
