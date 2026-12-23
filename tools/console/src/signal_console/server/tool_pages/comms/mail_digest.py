"""The mail digest page's data: the last run, each account's window and what needs the owner.

`view` reads only local files (`state.json`, its modified time, the log's tail, `schedule.psd1`),
so it runs on every poll. Where a run is (going, ended) comes from the digest's log via
`_digest_runs`, since the digest saves state.json before Claude starts too and the assignment
checker saves it as well. `start_digest_run` is the page's one action, `mail-digest --now`
(detached, lock-guarded). The assignment checker is never started from here: it may need Duo.
"""

import asyncio
import re
from pathlib import Path
from typing import Any

from signal_console.server.tool_pages.comms._digest_runs import (
    RunEndWatch,
    read_marks,
    run_phase,
)
from signal_console.server.tool_pages.comms._shared import (
    cli,
    iso_from_unix,
    mtime_iso,
    read_json,
    repo_path,
    shown,
    tail,
)
from signal_console.server.tool_pages.frame import ProviderContext, ToolReadError

PROJECT = "mail-digest"
RUN_NOW = "uv run --project tools/mail-digest --frozen --no-sync mail-digest --now"
STATE_FIX = (
    "The next run starts fresh (it re-reads a few days of mail). "
    "A copy of the bad file is kept as state.json.corrupt."
)
ALREADY_GOING = "a run is already going"
LOG_SCAN_LINES = 200
LOG_TAIL_LINES = 10
# The run's own timeout is 30 minutes (RUN_TIMEOUT_S); an account whose window is older
# than the run's end by more than that plus slack was left behind by its run.
BEHIND_AFTER_S = 45 * 60
RUN_TIMES = re.compile(r"RunTimes\s*=\s*@\(([^)]*)\)")
CLOCK_TIME = re.compile(r"'(\d{1,2}:\d{2})'")
NAME_CHARS = 80
DETAIL_CHARS = 600
LOG_LINE_CHARS = 300


def _load(tool_dir: Path) -> tuple[dict[str, Any] | None, float | None]:
    """(state.json's object, its modified time); (None, None) when there is no state yet.

    Raises:
        ToolReadError: The file is there but isn't a JSON object.
    """
    state_path = tool_dir / ".state" / "state.json"
    try:
        state = read_json(state_path)
    except ToolReadError as error:
        raise ToolReadError(error.words, STATE_FIX, RUN_NOW) from error
    if state is None:
        return None, None
    if not isinstance(state, dict):
        raise ToolReadError("state.json couldn't be read", STATE_FIX, RUN_NOW)
    return state, state_path.stat().st_mtime


def _run_times(tool_dir: Path) -> list[str]:
    """The `HH:MM` values of `RunTimes` in `schedule.psd1` (none when it isn't readable)."""
    try:
        text = (tool_dir / "schedule.psd1").read_text(encoding="utf-8")
    except OSError:
        return []
    block = RUN_TIMES.search(text)
    return CLOCK_TIME.findall(block.group(1)) if block else []


def _accounts(state: dict[str, Any], ended: float | None) -> list[dict[str, Any]]:
    """One row per alias in `searched_until`: its window's end and whether it fell behind."""
    windows = state.get("searched_until")
    rows = []
    for alias, until in sorted(windows.items()) if isinstance(windows, dict) else []:
        is_number = isinstance(until, int | float) and not isinstance(until, bool)
        rows.append(
            {
                "alias": shown(alias, NAME_CHARS),
                "searched_until": iso_from_unix(until),
                "behind": ended is not None and is_number and ended - until > BEHIND_AFTER_S,
            }
        )
    return rows


def _strings(raw: object) -> list[str]:
    """The strings of a list, each cleaned and cut (a hand-edited file may hold anything)."""
    return (
        [shown(item, DETAIL_CHARS) for item in raw if isinstance(item, str)]
        if isinstance(raw, list)
        else []
    )


def _pending(raw: object) -> list[dict[str, Any]]:
    """The announcements a run couldn't deliver: their sentence (email-derived) and first try."""
    rows = [row for row in raw if isinstance(row, dict)] if isinstance(raw, list) else []
    return [
        {
            "sentence": shown(row.get("sentence", ""), DETAIL_CHARS),
            "first_seen": iso_from_unix(row.get("first_seen")),
        }
        for row in rows
    ]


def _failures(state: dict[str, Any]) -> int:
    value = state.get("failures")
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def _fields(state: dict[str, Any] | None, ended: float | None, cost: str | None) -> dict[str, Any]:
    """has_state, last_run, accounts, needs_review and pending from the state file."""
    raw = state or {}
    return {
        "has_state": state is not None,
        "last_run": {
            "ended_at": iso_from_unix(ended),
            "failures": _failures(raw),
            "cost_usd": cost,
        },
        "accounts": _accounts(raw, ended),
        "needs_review": _strings(raw.get("needs_review")),
        "pending": _pending(raw.get("pending")),
    }


class MailDigestProvider:
    """Provides the mail digest page and its Run now action."""

    tool = PROJECT

    def __init__(self) -> None:
        self._page_start: float | None = None  # Unix s when Run now was pressed
        self._watch = RunEndWatch()
        # The last view read while no run was going: what the page keeps showing mid-run.
        self._settled: dict[str, Any] | None = None

    async def view(self, ctx: ProviderContext) -> dict[str, Any]:
        """The last finished run's facts, and whether a run is going now.

        Raises:
            ToolReadError: `state.json` is there but unreadable.
        """
        tool_dir = ctx.repo_root / "tools" / PROJECT
        state, modified = await asyncio.to_thread(_load, tool_dir)
        log_path = tool_dir / ".state" / "mail-digest.log"
        lines, run_times, email_at = await asyncio.to_thread(
            lambda: (
                tail(log_path, LOG_SCAN_LINES),
                _run_times(tool_dir),
                mtime_iso(tool_dir / ".state" / "digest-email.txt"),
            )
        )
        marks = read_marks(lines)
        phase = run_phase(marks, modified, self._page_start, ctx.now().timestamp())
        finished = phase.finished_end
        # Without a saved end line (log rotated) the state's time stands in, with no cost.
        live = {
            **_fields(
                state,
                finished if finished is not None else modified,
                marks.cost if finished else None,
            ),
            "digest_email_at": email_at,
            "run_times": run_times,
        }
        if phase.since is not None:
            self._watch.note_busy(finished)
            # Mid-run, needs_review lists every editable file, not real review flags: keep the
            # last settled facts (none yet when the console started mid-run: unknown until the end).
            base = self._settled if self._settled is not None else {**live, "needs_review": []}
            return {
                **base,
                "running_since": iso_from_unix(phase.since),
                "running_from_page": phase.is_from_page,
            }
        self._page_start = None
        self._write_end_rows(ctx, finished, live)
        self._settled = live
        return {**live, "running_since": None, "running_from_page": False}

    def _write_end_rows(
        self, ctx: ProviderContext, finished_end: float | None, live: dict[str, Any]
    ) -> None:
        """Write `run ended` and `review flag` rows once per run end (never at a baseline)."""
        added = self._watch.run_ended(finished_end, frozenset(live["needs_review"]))
        if added is None:
            return
        last = live["last_run"]
        if last["failures"]:
            ctx.activity.record("run", f"run ended: failed ({last['failures']} in a row)")
        else:
            cost = f" · ${last['cost_usd']}" if last["cost_usd"] else ""
            ctx.activity.record("run", f"run ended: worked{cost}")
        for path in sorted(added):
            ctx.activity.record("review", f"review flag: {path} (the guard couldn't check an edit)")

    async def start_run(self, ctx: ProviderContext) -> dict[str, Any]:
        """Start `mail-digest --now`: `{started: True}`, or `{started: False, words}`.

        The press time is taken before the command: the background run can log its start
        before the command returns.

        Raises:
            ToolReadError: uv isn't installed, or the command didn't answer in time.
        """
        requested = ctx.now().timestamp()
        result = await cli.run(PROJECT, "--now")
        if result.code == 0:
            self._page_start = requested
            ctx.activity.record("run", "run started from this page")
            return {"started": True}
        if "is running" in result.stderr:
            return {"started": False, "words": ALREADY_GOING}
        return {"started": False, "words": f"couldn't start it: {cli.error_words(result)}"}

    async def advanced(self, ctx: ProviderContext) -> dict[str, Any]:
        """The files the run keeps, the announced-key count, the checker and the log's tail."""
        tool_dir = ctx.repo_root / "tools" / PROJECT
        state_dir = tool_dir / ".state"
        state, _ = await asyncio.to_thread(_safe_load, tool_dir)
        announced = (state or {}).get("announced")
        email = state_dir / "digest-email.txt"

        def show(path: Path) -> str:
            return repo_path(path, ctx.repo_root)

        return {
            "state_file": show(state_dir / "state.json"),
            "log_file": show(state_dir / "mail-digest.log"),
            "prompt_file": show(state_dir / "prompts" / "mail-digest.md"),
            "digest_email": {"path": show(email), "built_at": mtime_iso(email)},
            "announced_keys": len(announced) if isinstance(announced, dict) else 0,
            "checker_configured": (tool_dir / "assignment-check.toml").is_file(),
            "log_tail": await asyncio.to_thread(
                tail, state_dir / "mail-digest.log", LOG_TAIL_LINES, LOG_LINE_CHARS
            ),
        }


def _safe_load(tool_dir: Path) -> tuple[dict[str, Any] | None, float | None]:
    """`_load`, but an unreadable state reads as no state (for facts the page can skip)."""
    try:
        return _load(tool_dir)
    except ToolReadError:
        return None, None


PROVIDER = MailDigestProvider()


async def start_digest_run(ctx: ProviderContext) -> dict[str, Any]:
    """Run now: the route's action (see `MailDigestProvider.start_run`)."""
    return await PROVIDER.start_run(ctx)
