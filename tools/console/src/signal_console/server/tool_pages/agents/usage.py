"""The usage page's data: tools/usage's `usage.json` through `signal_tasks.read_usage`.

`view` is the rate-limit windows (5-hour, weekly, Fable week) with each one's source and age,
the guard's verdict (`usage check --json`, cached), the subagent count and the file's age;
a read that catches the file mid-write serves the last good one. Each read after the first
also writes the activity rows a change implies (a percent moved, a window started over).
`advanced` is the state file's path, the error log's last lines and the sessions behind the
count.
"""

import asyncio
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any

from signal_tasks import LastReading, UsageSummary, UsageWindow, read_usage

from signal_console.paths import USAGE_FILE_PATH
from signal_console.server.tool_pages.agents._usage_guard import GuardReader
from signal_console.server.tool_pages.frame import ProviderContext, ToolReadError, clean_text

ERRORS_FILE = "errors.log"
ERRORS_TAIL_LINES = 10
ERROR_LINE_CHARS = 300
# (key in the view, name in the activity rows)
WINDOW_NAMES = (("five_hour", "5-hour window"), ("seven_day", "weekly window"))


class UsageProvider:
    """Provides the usage page."""

    tool = "usage"

    def __init__(self) -> None:
        # The view last served and the summary behind it (None until the first good read):
        # for a read that catches the file mid-write, for the activity diffs and for Advanced.
        self._last: dict[str, Any] | None = None
        self._summary: UsageSummary | None = None
        self._guard = GuardReader()

    async def view(self, ctx: ProviderContext) -> dict[str, Any]:
        """The windows, counts and age; the plan's usage `view`.

        Raises:
            ToolReadError: The file couldn't be read and no earlier read exists.
        """
        summary = await asyncio.to_thread(read_usage, USAGE_FILE_PATH, ctx.now())
        if summary is None:
            if self._last is None:
                raise ToolReadError("usage.json couldn't be read")
            return self._last
        view = {
            "has_file": USAGE_FILE_PATH.exists(),
            "five_hour": _window(summary.five_hour),
            "seven_day": _window(summary.seven_day),
            "fable_week": _window(summary.fable_week),
            "agents": summary.agents,
            "sessions": len(summary.sessions),
            "updated_at": _iso(summary.updated_at),
            "last_reading": _last_reading(summary.last_reading),
            "guard": await self._guard.read(),
        }
        if self._last is not None:  # the first read is only the baseline
            for key, name in WINDOW_NAMES:
                _record_change(ctx, name, self._last[key], view[key])
        self._last, self._summary = view, summary
        return view

    async def advanced(self, ctx: ProviderContext) -> dict[str, Any]:
        """The state file, the errors file and its tail, and the sessions seen."""
        errors_file = USAGE_FILE_PATH.parent / ERRORS_FILE
        # Read fresh: the page reads every part at once, so `view` may not have set
        # `_summary` yet on the first open. A mid-write read falls back to the last good one.
        summary = await asyncio.to_thread(read_usage, USAGE_FILE_PATH, ctx.now()) or self._summary
        sessions = summary.sessions if summary else {}
        return {
            "state_file": str(USAGE_FILE_PATH),
            "errors_file": str(errors_file),
            "errors_tail": await asyncio.to_thread(_tail, errors_file),
            "sessions": [
                {"id": sid, "agents": s.agents, "updated_at": _iso(s.updated_at)}
                for sid, s in sorted(sessions.items())
            ],
        }


def _iso(moment: datetime | None) -> str | None:
    return moment.isoformat() if moment else None


def _window(window: UsageWindow | None) -> dict[str, Any] | None:
    if window is None:
        return None
    return {
        "used_pct": window.used_pct,
        "resets_at": window.resets_at.isoformat(),
        "changed_at": _iso(window.changed_at),
        "seen_at": _iso(window.seen_at),
        "source": window.source,
    }


def _last_reading(last: LastReading | None) -> dict[str, Any] | None:
    if last is None:
        return None
    return {
        "window": last.window,
        "used_pct": last.used_pct,
        "at": _iso(last.changed_at),
        "source": last.source,
    }


def _record_change(
    ctx: ProviderContext, name: str, old: dict[str, Any] | None, new: dict[str, Any] | None
) -> None:
    """Write the activity row a window's change implies (none when it only appeared or went)."""
    if old is None or new is None:
        return
    if old["resets_at"] != new["resets_at"]:
        ctx.activity.record("reading", f"reading reset: {name} started over")
        return
    before, after = round(old["used_pct"]), round(new["used_pct"])
    if before != after:
        ctx.activity.record("reading", f"{name} {before}% → {after}%")


def _tail(path: Path) -> list[str]:
    """The last lines of the error log, cleaned and cut; [] when there is no log."""
    try:
        with path.open(encoding="utf-8", errors="replace") as handle:
            lines = deque(handle, maxlen=ERRORS_TAIL_LINES)
    except FileNotFoundError:
        return []
    return [clean_text(line.rstrip("\r\n"), ERROR_LINE_CHARS) for line in lines]


PROVIDER = UsageProvider()
