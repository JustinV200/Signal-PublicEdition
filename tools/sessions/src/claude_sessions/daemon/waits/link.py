"""SchedulerLink: how the sessions daemon reaches tools/scheduler for agent waits (spec 7.18, D14).

A wait is a scheduler item, made and deleted through the `scheduler` CLI as its own process,
so the sessions tool stays standalone. For a write the daemon reads the scheduler's write
token (`tools/scheduler/.state/token`) right then and passes it in SIGNAL_SCHEDULER_TOKEN,
and sets the creator itself, so a wait's owner comes from the daemon, never from the model.
An agent's own Bash has no token, so its `scheduler add` is refused.
"""

import asyncio
import json
import logging
import os
import subprocess
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from claude_sessions.config import REPO_ROOT

logger = logging.getLogger(__name__)

DEFAULT_SCHEDULER_DIR = REPO_ROOT / "tools" / "scheduler"
# Setup's Active switches (tools/setup active/state.py): {"inactive": [tool id, ...]}.
DEFAULT_ACTIVE_FILE = REPO_ROOT / ".setup" / "active.json"
SCHEDULER_TOOL_ID = "scheduler"
TOKEN_ENV = "SIGNAL_SCHEDULER_TOKEN"
COMMAND_TIMEOUT_S = 30.0
# How many recent runs are read to see which waits have fired.
HISTORY_LIMIT = 500
# The CLIs aren't on PATH; every Signal tool runs its CLI through uv in its own project.
UV_RUN = ("uv", "run", "--frozen", "--no-sync", "--project")
# The daemon runs windowless; without this every CLI call would flash a console on Windows.
NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

# Runs one `scheduler` command: (argv after "scheduler", JSON for stdin or None, token or
# None) -> the command's --json answer. Tests pass a fake scheduler CLI.
RunSchedulerCli = Callable[[list[str], Any, str | None], Awaitable[dict[str, Any]]]


class SchedulerError(RuntimeError):
    """The scheduler can't be used for waits right now, or its CLI failed; the message says why."""


@dataclass(frozen=True)
class SchedulerLink:
    """Where the scheduler lives and how its CLI is run.

    Attributes:
        tool_dir: tools/scheduler (its .venv and .state/token are read from here).
        active_file: Setup's Active state, to tell "switched off" from "not running".
        run_cli: Runs one CLI command; None means the real `uv run ... scheduler`.
    """

    tool_dir: Path = DEFAULT_SCHEDULER_DIR
    active_file: Path = DEFAULT_ACTIVE_FILE
    run_cli: RunSchedulerCli | None = None

    def refusal(self) -> str | None:
        """Why a new wait can't be made now, in words, or None when the scheduler is up.

        TODO: a stale token from a crashed scheduler daemon passes; the wait then fires when
        the daemon is back (or ends as missed, and its agent is told). Check liveness with
        `scheduler check` (k05) if that proves too loose.
        """
        if not (self.tool_dir / ".venv").is_dir():
            return "The scheduler isn't set up, so waits can't be made. Set it up in Settings."
        if SCHEDULER_TOOL_ID in _inactive_tools(self.active_file):
            return (
                "The scheduler is switched off (Settings > Tools), so waits can't be made. "
                "Ask the owner to switch it on."
            )
        try:
            token = self._token()
        except SchedulerError as error:
            return str(error)
        if token is None:
            return "The scheduler daemon hasn't started yet, so waits can't be made."
        return None

    async def call(self, argv: list[str], stdin: Any = None, creator: str | None = None) -> dict:
        """Run `scheduler <argv> --json`; a write (creator given) also gets the token.

        Args:
            argv: The command and its arguments.
            stdin: JSON sent on stdin, if the command reads any.
            creator: Who writes ("agent:<id>"); None for a read.

        Returns:
            The answer's JSON body when it says ok.

        Raises:
            SchedulerError: The command refused (its words) or couldn't be run.
        """
        full_argv = [*argv, "--json", *(["--creator", creator] if creator else [])]
        token = self._token() if creator else None
        run_cli = self.run_cli or self._run_real_cli
        answer = await run_cli(full_argv, stdin, token)
        if not answer.get("ok"):
            raise SchedulerError(_refusal_words(answer))
        return answer

    async def items_and_runs(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Every item, and the newest runs.

        Raises:
            SchedulerError: See call.
        """
        items = (await self.call(["list"]))["items"]
        runs = (await self.call(["history", "--limit", str(HISTORY_LIMIT)]))["runs"]
        return items, runs

    async def next_check(self, item_id: str) -> float | None:
        """When the item next fires (epoch seconds); None for an event trigger or on error."""
        try:
            next_runs = (await self.call(["show", item_id, "--count", "1"]))["next_runs"]
            return datetime.fromisoformat(next_runs[0]).timestamp() if next_runs else None
        except (SchedulerError, KeyError, ValueError, TypeError) as error:
            logger.warning("Couldn't read when wait item %s fires: %s", item_id, error)
            return None

    async def delete_item(self, item_id: str, agent_id: str) -> None:
        """Delete an agent's item; one already gone counts as deleted.

        Raises:
            SchedulerError: It's still there after the delete failed.
        """
        try:
            await self.call(["delete", item_id], creator=f"agent:{agent_id}")
        except SchedulerError:
            # Matching the scheduler's words for "unknown id" would be brittle; look instead.
            items = (await self.call(["list"]))["items"]
            if any(item.get("id") == item_id for item in items):
                raise

    def _token(self) -> str | None:
        """The scheduler's current write token, read fresh (its daemon rewrites it each start)."""
        try:
            text = (self.tool_dir / ".state" / "token").read_text(encoding="utf-8").strip()
        except FileNotFoundError:
            return None
        except OSError as error:
            raise SchedulerError(f"Couldn't read the scheduler's token: {error}") from error
        return text or None

    async def _run_real_cli(self, argv: list[str], stdin: Any, token: str | None) -> dict:
        """Run the real CLI through uv and parse its JSON answer."""
        env = {key: value for key, value in os.environ.items() if key != TOKEN_ENV}
        env["PYTHONUTF8"] = "1"
        if token:
            env[TOKEN_ENV] = token
        try:
            process = await asyncio.create_subprocess_exec(
                *UV_RUN, str(self.tool_dir), "scheduler", *argv,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
                creationflags=NO_WINDOW,
            )  # fmt: skip
        except OSError as error:
            raise SchedulerError(f"Couldn't start the scheduler's CLI: {error}") from error
        data = json.dumps(stdin).encode("utf-8") if stdin is not None else b""
        try:
            async with asyncio.timeout(COMMAND_TIMEOUT_S):
                stdout, stderr = await process.communicate(data)
        except TimeoutError as error:
            process.kill()
            raise SchedulerError("The scheduler's CLI didn't answer in time.") from error
        try:
            return json.loads(stdout.decode("utf-8", "replace"))
        except json.JSONDecodeError as error:
            words = stderr.decode("utf-8", "replace").strip() or "no answer"
            raise SchedulerError(f"The scheduler's CLI failed: {words}") from error


def _inactive_tools(active_file: Path) -> list[str]:
    """The tool ids setup has switched off; none when the file is missing or unreadable."""
    try:
        inactive = json.loads(active_file.read_text(encoding="utf-8")).get("inactive", [])
    except (OSError, ValueError, AttributeError):
        # Setup reads a bad file the same way: every tool counts as Active.
        return []
    return inactive if isinstance(inactive, list) else []


def _refusal_words(answer: dict) -> str:
    """A refused answer in words: its error, or its field errors one per line."""
    errors = answer.get("errors")
    if isinstance(errors, dict) and errors:
        return "The scheduler refused: " + "; ".join(f"{k}: {v}" for k, v in errors.items())
    return str(answer.get("error") or "The scheduler refused without saying why.")
