"""Read the page's four sources: the scheduler, the sessions daemon's waits, the tools
that offer the schedules contract, and setup's scheduled tasks.

A source that fails becomes a `SourceError` (the words of its error row), never an
exception, so one failing source never blanks the page.
"""

import json
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from signal_console.agents import DaemonClient, DaemonError
from signal_console.paths import REPO_ROOT
from signal_console.server.tool_pages.frame import (
    ToolReadError,
    last_line,
    load_registry,
    run_tool_cli,
    status_cache_for,
    tool_argv,
)
from signal_console.server.tool_pages.schedule._cli import SchedulerCall, run_check, run_scheduler
from signal_console.setup_cli import SetupRunner
from signal_console.tool_switches import SetupFailed

log = logging.getLogger(__name__)

APPROVAL_STATES = ("approved", "not_approved", "changed")
SETUP_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
MAX_REPOS = 200
REPOS_UNREADABLE = "sessions printed something the console can't read"
UNREADABLE_CHECK = "the scheduler's check printed nothing the console can read"


@dataclass(frozen=True)
class SourceError:
    """A source that couldn't be read: the words of its error row."""

    words: str


def to_local_iso(text: object) -> str | None:
    """`YYYY-MM-DD HH:MM:SS` (the daemon's local time) as local ISO; anything else None."""
    try:
        return datetime.strptime(str(text), SETUP_TIME_FORMAT).isoformat()
    except ValueError:
        return None


def contract_tools() -> dict[str, str]:
    """Every tool that offers the schedules contract, by id, with its display name."""
    try:
        registry = load_registry()
    except (OSError, ValueError, KeyError) as error:
        log.warning("couldn't read the tool registry for the schedules contract: %s", error)
        return {}
    return {tool: facts.name for tool, facts in registry.items() if facts.schedules}


async def read_items() -> list[dict] | SourceError:
    """`scheduler list --json`'s items, or why they couldn't be read."""
    try:
        reply = await run_scheduler(SchedulerCall(("list",)))
    except ToolReadError as error:
        return SourceError(f"Couldn't read Scheduler: {error.words}")
    items = reply.get("items")
    if reply.get("ok") is True and isinstance(items, list):
        return [item for item in items if isinstance(item, dict)]
    return SourceError(f"Couldn't read Scheduler: {reply.get('error') or 'it sent no items'}")


async def read_check() -> dict[str, Any]:
    """`scheduler check` as `{ok, words, fix, command}` (ok is exit 0)."""
    try:
        code, reply = await run_check()
    except ToolReadError as error:
        return {"ok": False, "words": error.words, "fix": None, "command": None}
    words = reply.get("words")
    if not isinstance(words, str):
        return {"ok": False, "words": UNREADABLE_CHECK, "fix": None, "command": None}
    return {
        "ok": code == 0,
        "words": words,
        "fix": reply.get("fix"),
        "command": reply.get("command"),
    }


async def read_commands() -> dict[str, Any]:
    """`scheduler commands list`: `{commands, state, approved_at, error, tool_clis}`.

    A failure reads as state `unknown` with the words in `error`.
    """
    unknown = {"commands": {}, "state": "unknown", "approved_at": None, "tool_clis": []}
    try:
        reply = await run_scheduler(SchedulerCall(("commands", "list")))
    except ToolReadError as error:
        return {**unknown, "error": error.words}
    if reply.get("ok") is not True or reply.get("state") not in APPROVAL_STATES:
        return {**unknown, "error": str(reply.get("error") or "it sent no approval state")}
    commands = reply.get("commands")
    clis = reply.get("tool_clis")
    return {
        "commands": commands if isinstance(commands, dict) else {},
        "state": reply["state"],
        "approved_at": reply.get("approved_at"),
        "error": None,
        "tool_clis": clis if isinstance(clis, list) else [],
    }


def local_wait(wait: dict) -> dict:
    """A daemon wait view with `since` and `next_check` as local ISO."""
    return {
        **wait,
        "since": to_local_iso(wait.get("since")),
        "next_check": to_local_iso(wait.get("next_check")),
    }


async def fetch_waits(daemon: DaemonClient) -> list[dict]:
    """The daemon's open waits, times as local ISO.

    Raises:
        DaemonError: The daemon couldn't be reached or refused.
    """
    reply = await daemon.call("list_waits")
    waits = reply.get("waits") if isinstance(reply, dict) else None
    return [local_wait(wait) for wait in waits or [] if isinstance(wait, dict)]


async def read_waits(daemon: DaemonClient) -> list[dict] | SourceError:
    """The open waits, or why they couldn't be read."""
    try:
        return await fetch_waits(daemon)
    except DaemonError as error:
        return SourceError(f"Agent waits couldn't be read: {error.public_text()}")


async def read_contract(tool: str, name: str) -> list[dict] | SourceError:
    """`<tool> schedules --json`'s rows, or why they couldn't be read."""
    # A tool without a CLI here (no pyproject): no rows, no error.
    if not (REPO_ROOT / "tools" / tool / "pyproject.toml").is_file():
        return []
    try:
        result = await run_tool_cli(tool_argv(tool, tool, "schedules", "--json"))
    except ToolReadError as error:
        return SourceError(f"{name} couldn't be read: {error.words}")
    try:
        reply = json.loads(result.stdout) if result.code == 0 else None
        schedules = reply.get("schedules")
    except (ValueError, AttributeError):
        reply, schedules = None, None
    if isinstance(schedules, list):
        # The contract version is the reply's, not the row's: stamp it so the row builder
        # can tell a v2 tool from one still printing v1.
        return [
            {**row, "version": reply.get("version")} for row in schedules if isinstance(row, dict)
        ]
    line = last_line(result.stderr) or last_line(result.stdout) or "it printed nothing"
    return SourceError(f"{name} couldn't be read: {line.removeprefix(f'{tool}: ')}")


async def read_repos() -> list[dict[str, str]]:
    """`sessions repos --json` as `[{name, path}]` (at most 200).

    Raises:
        ToolReadError: sessions failed, printed no JSON list, or couldn't be run.
    """
    result = await run_tool_cli(tool_argv("sessions", "sessions", "repos", "--json"))
    if result.code != 0:
        line = last_line(result.stderr) or last_line(result.stdout) or "sessions repos failed"
        raise ToolReadError(line.removeprefix("sessions: ").removeprefix("error: "))
    try:
        rows = json.loads(result.stdout)
    except ValueError:
        rows = None
    if not isinstance(rows, list):
        raise ToolReadError(REPOS_UNREADABLE)
    repos = [
        {"name": row["name"], "path": row["path"] if isinstance(row.get("path"), str) else ""}
        for row in rows
        if isinstance(row, dict) and isinstance(row.get("name"), str)
    ]
    return repos[:MAX_REPOS]


def _is_readable(tool: str, rows: list[dict]) -> bool:
    """Decision 7: set up and Active (a tool that isn't set up has no venv to run)."""
    row = next((r for r in rows if r.get("id") == tool), None)
    return row is not None and row.get("state") != "not_set_up" and row.get("active") is not False


async def read_setup(runner: SetupRunner) -> tuple[list[dict] | SourceError, list[str]]:
    """Setup's scheduled tasks, and the contract tools worth reading.

    When setup's status can't be read, every contract tool is read.
    """
    tools = list(contract_tools())
    try:
        snapshot = await status_cache_for(runner).snapshot()
    except SetupFailed as error:
        return SourceError(f"Setup's tasks couldn't be read: {error}"), tools
    readable = [tool for tool in tools if _is_readable(tool, snapshot.rows)]
    if snapshot.autostart_error:
        return SourceError(f"Setup's tasks couldn't be read: {snapshot.autostart_error}"), readable
    return snapshot.autostart, readable
