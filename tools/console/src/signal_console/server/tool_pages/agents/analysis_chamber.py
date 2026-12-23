"""The analysis chamber page's data: its runs, from the tool's own command line.

`view` runs `analysis-chamber list` (the daemon's JSON) newest first, with a failed run's
last error from `status <id>` (read once per run and update). When the list fails it runs
`analysis-chamber check` and shows that command's own words, fix and command. Each read
after the first writes the activity rows a run's change implies. `advanced` is the daemon
log folder from the tool's config.toml. `cancel` and `run_status` serve the page's routes.
"""

import json
import os
import re
import tomllib
from typing import Any

from signal_console.server.tool_pages.frame import (
    CliResult,
    ProviderContext,
    ToolReadError,
    last_line,
    run_tool_cli,
    tool_argv,
)

PROJECT = "analysis-chamber"
CONFIG_TOML = ("tools", PROJECT, "config.toml")
DEFAULT_LOG_DIR = r"%LOCALAPPDATA%\analysis-chamber"
# A run id: lowercase words joined by `-`; it can't start with `-`, so it is never a flag.
RUN_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
MAX_RUN_ID_CHARS = 120
RUN_FIELDS = (
    "run_id",
    "question",
    "phase",
    "status",
    "percent",
    "queue_position",
    "personal",
    "updated_at",
)
ENDED_STATUSES = ("done", "failed", "cancelled")
MAX_REMEMBERED_ERRORS = 200
# The CLI starts its error lines with this; the page shows what follows.
CLI_ERROR_PREFIX = "analysis-chamber: "


def check_run_id(run_id: Any) -> str:
    """`run_id` when it is a run id.

    Raises:
        ValueError: It isn't a string of lowercase words joined by `-` (at most 120 characters).
    """
    if (
        not isinstance(run_id, str)
        or len(run_id) > MAX_RUN_ID_CHARS
        or not RUN_ID.fullmatch(run_id)
    ):
        raise ValueError("run must be a run id")
    return run_id


async def _cli(*args: str) -> CliResult:
    """Run `analysis-chamber <args>` from its own environment."""
    return await run_tool_cli(tool_argv(PROJECT, PROJECT, *args))


def _error_words(result: CliResult) -> str:
    """The CLI's last error line, without its `analysis-chamber:` lead."""
    line = last_line(result.stderr) or last_line(result.stdout) or "it printed nothing"
    return line.removeprefix(CLI_ERROR_PREFIX)


def _json(result: CliResult) -> dict[str, Any]:
    """The CLI's JSON object.

    Raises:
        ToolReadError: Its exit code is not 0, or it didn't print a JSON object.
    """
    if result.code != 0:
        raise ToolReadError(_error_words(result))
    try:
        data = json.loads(result.stdout)
    except ValueError as error:
        raise ToolReadError("analysis-chamber printed something the console can't read") from error
    if not isinstance(data, dict):
        raise ToolReadError("analysis-chamber printed something the console can't read")
    return data


async def run_status(ctx: ProviderContext, run_id: str) -> dict[str, Any]:
    """`analysis-chamber status <run_id>` as printed (the page's Details block).

    Raises:
        ValueError: `run_id` isn't a run id.
        ToolReadError: The command failed or timed out.
    """
    return _json(await _cli("status", check_run_id(run_id)))


async def cancel(ctx: ProviderContext, run_id: str) -> None:
    """`analysis-chamber cancel <run_id>`.

    Raises:
        ValueError: `run_id` isn't a run id.
        ToolReadError: The command failed (its last line is the words) or timed out.
    """
    result = await _cli("cancel", check_run_id(run_id))
    if result.code != 0:
        raise ToolReadError(_error_words(result))


class ChamberProvider:
    """Provides the analysis chamber page."""

    tool = PROJECT

    def __init__(self) -> None:
        # The runs last served by id (None until the first read): the baseline for diffs.
        self._last: dict[str, dict[str, Any]] | None = None
        # (run id, updated_at) -> a failed run's last_error, so `status` runs once per update.
        self._errors: dict[tuple[str, str], str | None] = {}

    async def view(self, ctx: ProviderContext) -> dict[str, Any]:
        """`{runs: [run, ...]}`, newest `updated_at` first.

        Raises:
            ToolReadError: The list failed (with the check's words, fix and command when it
                has them), or timed out.
        """
        result = await _cli("list")
        if result.code != 0:
            raise await self._why_unreadable(result)
        runs = [await self._run(row) for row in _json(result).get("runs") or [] if _is_run(row)]
        runs.sort(key=lambda run: str(run["updated_at"] or ""), reverse=True)
        current = {run["run_id"]: run for run in runs}
        if self._last is not None:  # the first read is only the baseline
            for run_id, run in current.items():
                _record_change(ctx, self._last.get(run_id), run)
        self._last = current
        return {"runs": runs}

    async def advanced(self, ctx: ProviderContext) -> dict[str, Any]:
        """`{log_dir}`: the daemon log folder from config.toml (or its default), expanded.

        Raises:
            ToolReadError: config.toml exists but isn't valid TOML.
        """
        path = ctx.repo_root.joinpath(*CONFIG_TOML)
        try:
            with path.open("rb") as handle:
                configured = tomllib.load(handle).get("log_dir")
        except FileNotFoundError:
            configured = None
        except tomllib.TOMLDecodeError as error:
            raise ToolReadError("the chamber's config.toml isn't valid TOML") from error
        log_dir = configured if isinstance(configured, str) else DEFAULT_LOG_DIR
        return {"log_dir": os.path.expandvars(log_dir)}

    async def _run(self, row: dict[str, Any]) -> dict[str, Any]:
        """The list row's fields, plus `last_error` (read for a failed run only)."""
        run = {key: row.get(key) for key in RUN_FIELDS}
        run["last_error"] = await self._last_error(run) if run["status"] == "failed" else None
        return run

    async def _last_error(self, run: dict[str, Any]) -> str | None:
        key = (str(run["run_id"]), str(run["updated_at"]))
        if key not in self._errors:
            try:
                reply = _json(await _cli("status", check_run_id(run["run_id"])))
                self._errors[key] = reply.get("last_error")
            except (ToolReadError, ValueError):
                return None  # not remembered, so the next read tries again
            while len(self._errors) > MAX_REMEMBERED_ERRORS:
                del self._errors[next(iter(self._errors))]
        return self._errors[key]

    @staticmethod
    async def _why_unreadable(listed: CliResult) -> ToolReadError:
        """The words for a failed list: the tool's own `check`, else the list's last line."""
        try:
            checked = await _cli("check")
            line = json.loads(last_line(checked.stdout))
            if checked.code != 0 and isinstance(line, dict) and line.get("words"):
                return ToolReadError(line["words"], line.get("fix"), line.get("command"))
        except (ToolReadError, ValueError):
            pass  # fall back to the list's own words
        return ToolReadError(_error_words(listed))


def _is_run(row: Any) -> bool:
    return isinstance(row, dict) and isinstance(row.get("run_id"), str)


def _record_change(ctx: ProviderContext, old: dict[str, Any] | None, run: dict[str, Any]) -> None:
    """Write the activity row a run's change implies (none for a run first seen now)."""
    if old is None or (old["status"] == run["status"] and old["phase"] == run["phase"]):
        return
    name = f"run {run['run_id']}"
    if run["status"] in ENDED_STATUSES and old["status"] != run["status"]:
        words = f"{name} failed: {run['last_error']}" if run["status"] == "failed" else None
        ctx.activity.record(run["status"], words or f"{name} {run['status']}")
    elif old["phase"] != run["phase"]:
        # A queued run has no percent yet: say nothing rather than `None%`.
        percent = f" ({run['percent']}%)" if run["percent"] is not None else ""
        ctx.activity.record("moved", f"{name} moved to {run['phase']}{percent}")


PROVIDER = ChamberProvider()
