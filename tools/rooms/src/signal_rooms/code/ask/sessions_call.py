"""Start and read a room request through the `sessions room-request` command.

Part of code/ask. The JSON goes on stdin, so the question is never on a command line. The child
inherits our environment, which is how a proof run points it at its own sessions daemon.
"""

import json
import logging
import os
import subprocess
from typing import Any

from signal_rooms.code.ask.model import AskError
from signal_rooms.paths import REPO_ROOT
from signal_rooms.programs import program

logger = logging.getLogger(__name__)

START_TIMEOUT_S = 90  # it may have to start the sessions daemon
RESULT_TIMEOUT_S = 45
_RESULT_STATES = ("working", "done", "failed", "unknown")


def _run(sub: str, args: dict[str, Any], timeout_s: float) -> dict[str, Any]:
    """One `room-request <sub>` call; the reply object."""
    project = str(REPO_ROOT / "tools" / "sessions")
    command = ["run", "--project", project, "--frozen", "--no-sync"]
    command += ["sessions", "room-request", sub]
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
        raise AskError(f"sessions room-request {sub} didn't run: {error}") from error
    if done.returncode != 0:
        logger.warning("ask: sessions: %s", done.stderr.decode("utf-8", errors="replace").strip())
        raise AskError(f"sessions room-request {sub} exited with {done.returncode}")
    try:
        reply = json.loads(done.stdout.decode("utf-8"))
    except ValueError as error:
        raise AskError(f"sessions room-request {sub} didn't answer with JSON") from error
    if not isinstance(reply, dict):
        raise AskError(f"sessions room-request {sub} answered with the wrong shape")
    return reply


def start_request(args: dict[str, Any]) -> tuple[str, str]:
    """Start the request's agent; (agent id, turn id).

    Raises:
        AskError: the call failed or the reply has the wrong shape.
    """
    reply = _run("start", args, START_TIMEOUT_S)
    agent, turn = reply.get("agent_id"), reply.get("turn_id")
    if not isinstance(agent, str) or not isinstance(turn, str):
        raise AskError("sessions started a request without ids")
    return agent, turn


def request_result(room: str, agent_id: str, turn_id: str) -> dict[str, Any]:
    """The request's {"state", "text", "error"}.

    Raises:
        AskError: the call failed or the reply has the wrong shape.
    """
    args = {"room": room, "agent_id": agent_id, "turn_id": turn_id}
    reply = _run("result", args, RESULT_TIMEOUT_S)
    if reply.get("state") not in _RESULT_STATES or not isinstance(reply.get("text"), str):
        raise AskError("sessions answered a result with the wrong shape")
    return reply
