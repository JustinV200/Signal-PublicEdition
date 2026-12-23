"""The job hunt page's data: the run's state, the scheduled task, the log tail and applications.

`view` reads the status command (commands.py: the run's words), setup's task row (through the
frame's shared status cache), and applications.csv together. Each read after the
first writes activity rows
for what changed: a run started or ended, and each new application row. The first read is
the baseline. Nothing here runs account.ps1 or reads a password.
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from signal_console.server.tool_pages.desk._shared import parse_summary
from signal_console.server.tool_pages.desk.jobhunt.applications import kind_of, read_applications
from signal_console.server.tool_pages.desk.jobhunt.commands import status_argv
from signal_console.server.tool_pages.desk.jobhunt.extras import APPLICATIONS_FILE, read_extras
from signal_console.server.tool_pages.desk.jobhunt.resume_files import read_resume_options
from signal_console.server.tool_pages.desk.jobhunt.runs import (
    log_tail,
    logs_folder,
    newest_log,
    run_state,
)
from signal_console.server.tool_pages.frame import (
    ProviderContext,
    ToolReadError,
    read_status,
    run_tool_cli,
)

TOOL = "jobhunt"
STATUS_TIMEOUT_S = 20.0
MAX_ACTIVITY_ROWS = 20
ENDED = ("finished", "stopped", "failed")
FLAGGED_WORDS = "reference company, emailed to you"


async def _read_run(ctx: ProviderContext) -> dict[str, Any]:
    """The status command as the `run` block; one that can't run reads as `unknown`."""
    try:
        result = await run_tool_cli(status_argv(ctx.repo_root), timeout_s=STATUS_TIMEOUT_S)
    except ToolReadError as error:
        return {"state": "unknown", "words": error.words, "fix": None, "at": None}
    return run_state(result.code, parse_summary(result.stdout))


async def _read_task(ctx: ProviderContext) -> tuple[dict[str, Any] | None, str | None]:
    """(the `task` block, the `task_error`): one of them is None."""
    try:
        status = await read_status(ctx.setup, TOOL, ctx.repo_root)
    except ToolReadError as error:
        return None, error.words
    if status.get("autostart_error"):
        return None, str(status["autostart_error"])
    row = status.get("autostart")
    if row is None:
        return {"state": "missing", "running": False, "next_run": None}, None
    return {
        "state": row.get("state"),
        "running": row.get("running") is True,
        "next_run": row.get("next_run"),
    }, None


def _application_words(row: dict[str, Any]) -> str | None:
    """The activity words for a new CSV row, or None for a status the page doesn't word."""
    kind = kind_of(row["status"])
    if kind is None:
        return None
    if kind == "flagged":
        return f"flagged: {row['company']} · {FLAGGED_WORDS}"
    word = "needs info" if kind == "needs-info" else kind
    return f"{word}: {row['company']} · {row['title']}"


class JobhuntProvider:
    """Provides the job hunt page."""

    tool = TOOL

    def __init__(self) -> None:
        # What the last read saw (None until the first read): the baseline for activity rows.
        self._is_baselined = False
        self._state = "none"
        self._log: str | None = None
        # Rows seen in the CSV; None until a clean read (the first, or the one after an error).
        self._total: int | None = None

    async def view(self, ctx: ProviderContext) -> dict[str, Any]:
        """The 2.3 view: run, task, task_error, log (while going) and applications."""
        logs = logs_folder(ctx.repo_root)
        run, (task, task_error), (applications, rows) = await asyncio.gather(
            _read_run(ctx),
            _read_task(ctx),
            asyncio.to_thread(
                read_applications, ctx.repo_root.joinpath(*APPLICATIONS_FILE), ctx.now().date()
            ),
        )
        log = None
        if run["state"] == "going":
            name = await asyncio.to_thread(newest_log, logs)
            tail = await asyncio.to_thread(log_tail, logs / name) if name else []
            log = {"name": name, "tail": tail} if name else None
        self._record(ctx, run, log, rows, applications["error"] is not None)
        return {
            "run": run,
            "task": task,
            "task_error": task_error,
            "log": log,
            "applications": applications,
        }

    @property
    def choices(self) -> dict[str, Callable[[ProviderContext], Awaitable[dict[str, Any]]]]:
        """The Select lists this page's settings read: the resume Word files."""
        return {"resume-files": self.resume_files}

    async def resume_files(self, ctx: ProviderContext) -> dict[str, Any]:
        """The resume folder's `.docx` names as Select options, `none` first.

        Raises:
            ToolReadError: The resume folder can't be read.
        """
        return await asyncio.to_thread(read_resume_options, ctx.repo_root)

    async def advanced(self, ctx: ProviderContext) -> dict[str, Any]:
        """The 2.3 advanced part: accounts, files, the last scan and the email count."""
        return await asyncio.to_thread(read_extras, ctx.repo_root)

    def _record(
        self,
        ctx: ProviderContext,
        run: dict[str, Any],
        log: dict[str, Any] | None,
        rows: list[dict[str, Any]],
        has_csv_error: bool,
    ) -> None:
        """Write a row for each change since the last read; the first read is a baseline.

        A CSV error cuts the rows short, so it re-baselines: once the file reads again, its
        old rows aren't new. A state of `unknown` (a status.ps1 timeout, say) is not a change.
        """
        name = log["name"] if log else None
        if self._is_baselined:
            if name and name != self._log:
                ctx.activity.record("run", f"run started ({name})")
            if self._state == "going" and run["state"] in ENDED:
                ctx.activity.record("run", f"run ended: {run['words']}")
            if self._total is not None:
                for row in rows[self._total :][:MAX_ACTIVITY_ROWS]:
                    words = _application_words(row)
                    if words:
                        ctx.activity.record("application", words)
        self._is_baselined = True
        if run["state"] != "unknown":
            self._state = run["state"]
        self._log = name or self._log
        self._total = None if has_csv_error else len(rows)


PROVIDER = JobhuntProvider()
