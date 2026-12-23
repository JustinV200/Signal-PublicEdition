"""Run the scheduler's own command line for the page, with a write token for writes.

A read runs with SIGNAL_SCHEDULER_TOKEN removed from the child's environment. A write reads
`tools/scheduler/.state/token` afresh and passes it only in the child's environment (never
in argv, a log or a reply). With no token file a write runs without it and the CLI refuses
in its own words. The scheduler prints a JSON object for exit 0 and exit 1 alike.
TODO: r01 folds this runner and the frame's `run_tool_cli` together (that one has no stdin
or environment parameter, and other pages share it in this wave).
"""

import asyncio
import json
import logging
import os
from dataclasses import dataclass

from signal_console.launch import clean_env
from signal_console.paths import REPO_ROOT
from signal_console.server.tool_pages.frame import (
    TOOL_CLI_TIMEOUT_S,
    CliResult,
    ToolReadError,
    last_line,
    tool_argv,
)

log = logging.getLogger(__name__)

TOKEN_FILE = REPO_ROOT / "tools" / "scheduler" / ".state" / "token"
TOKEN_ENV = "SIGNAL_SCHEDULER_TOKEN"
CREATOR = "page"
# The scheduler waits up to 120 s for the desktop dialog plus 30 s to start it.
DIALOG_CALL_TIMEOUT_S = 160.0
_CHILD_ENV = {"PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}


@dataclass(frozen=True)
class SchedulerCall:
    """One scheduler command: its arguments (no `--json` or `--creator`), stdin and kind."""

    args: tuple[str, ...]
    stdin: object = None
    is_write: bool = False
    timeout_s: float = TOOL_CLI_TIMEOUT_S


def scheduler_argv(*args: str) -> list[str]:
    """The argv that runs `scheduler <args>` from its own environment (tests patch this)."""
    return tool_argv("scheduler", "scheduler", *args)


def read_write_token() -> str | None:
    """The scheduler's write token, or None when it has none (never logged)."""
    try:
        return TOKEN_FILE.read_text(encoding="utf-8").strip() or None
    except FileNotFoundError:
        return None
    except OSError as error:
        log.warning("couldn't read the scheduler's token file (%s)", type(error).__name__)
        return None


def _command_words(call: SchedulerCall) -> str:
    return " ".join(call.args[:2] if call.args[0] == "commands" else call.args[:1])


async def _exec(argv: list[str], env: dict[str, str], stdin: str | None, call: SchedulerCall):
    """Run `argv` with text on stdin; kill it when it takes longer than the call allows."""
    words = _command_words(call)
    try:
        process = await asyncio.create_subprocess_exec(
            *argv,
            cwd=REPO_ROOT,
            env=env,
            stdin=asyncio.subprocess.DEVNULL if stdin is None else asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError as error:
        raise ToolReadError(f"{argv[0]} isn't installed") from error
    try:
        sent = None if stdin is None else stdin.encode("utf-8")
        out, err = await asyncio.wait_for(process.communicate(sent), call.timeout_s)
    except TimeoutError as error:
        process.kill()
        await process.wait()
        raise ToolReadError(f"scheduler {words} didn't answer in {call.timeout_s:.0f} s") from error
    return CliResult(
        process.returncode or 0, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")
    )


async def run_scheduler_coded(call: SchedulerCall) -> tuple[int, dict]:
    """Run the command; return its exit code (0 or 1) and the JSON object it printed.

    Raises:
        ToolReadError: uv isn't installed, it timed out, or it printed no JSON object.
    """
    creator = ("--creator", CREATOR) if call.is_write else ()
    argv = scheduler_argv(*call.args, "--json", *creator)
    env = {k: v for k, v in clean_env(os.environ).items() if k != TOKEN_ENV} | _CHILD_ENV
    token = read_write_token() if call.is_write else None
    if token:
        env[TOKEN_ENV] = token
    stdin = None if call.stdin is None else json.dumps(call.stdin)
    result = await _exec(argv, env, stdin, call)
    try:
        reply = json.loads(result.stdout)
    except ValueError:
        reply = None
    if result.code not in (0, 1) or not isinstance(reply, dict):
        detail = last_line(result.stderr) or "nothing"
        raise ToolReadError(
            f"scheduler {_command_words(call)} printed nothing the console can read: {detail}"
        )
    return result.code, reply


async def run_scheduler(call: SchedulerCall) -> dict:
    """Run the command and return the JSON object it printed (ToolReadError as above)."""
    return (await run_scheduler_coded(call))[1]


async def run_check() -> tuple[int, dict]:
    """`scheduler check`: its exit code (0 healthy) and its one JSON line."""
    return await run_scheduler_coded(SchedulerCall(("check",)))
