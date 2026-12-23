"""The Scheduler page's data: scheduler items, agent waits, tool schedules and setup's tasks
merged into one list of rows (see README.md for the shapes).

`view` reads the scheduler's list and health on every read (both cheap), the tools' schedules
(30 s cache) and `commands list` (60 s cache, failures cached too). Each read after the first
writes an activity row for a run it hasn't seen. It also nudges a setup task list older than
60 s to re-read in the background (`nudge_setup`). `advanced` reads fresh, uncached.
"""

import asyncio
import sys
import time
from datetime import UTC, datetime
from typing import Any

from signal_console.server.tool_pages.frame import ProviderContext, StatusCache, status_cache_for
from signal_console.server.tool_pages.schedule._advanced import advanced_payload, read_caps
from signal_console.server.tool_pages.schedule._rows import Sources, merge_rows
from signal_console.server.tool_pages.schedule._sources import (
    SourceError,
    contract_tools,
    read_check,
    read_commands,
    read_contract,
    read_items,
    read_setup,
    read_waits,
)

CONTRACT_TTL_S = 30.0
COMMANDS_TTL_S = 60.0
SETUP_FRESH_S = 60.0
ERROR_PREFIX = "error:"
RUN_SOURCES = ("scheduler", "agent")


def nudge_setup(cache: StatusCache, now: datetime) -> None:
    """While the page polls, re-read setup's task list in the background once it is older than
    a minute, so a task changed outside the console shows within about a minute.

    A snapshot with no readable `checked_at` counts as stale. A targeted refresh also re-reads
    the full `setup autostart` list (setup_snapshot/reads.py).
    """
    if cache.is_refreshing:  # one read at a time; a failing setup must not queue one per poll
        return
    held = cache.peek()
    try:
        checked = datetime.fromisoformat(held.checked_at) if held else None
    except ValueError:
        checked = None
    is_stale = checked is None or checked.tzinfo is None
    if is_stale or (now - checked).total_seconds() > SETUP_FRESH_S:
        cache.refresh_soon(["scheduler"])


class SchedulerProvider:
    """Provides the Scheduler page."""

    tool = "scheduler"

    def __init__(self) -> None:
        self._commands_cache: tuple[float, dict[str, Any]] | None = None
        self._contract_cache: dict[str, tuple[float, list[dict] | SourceError]] = {}
        # Item id -> its `last_run.at` as last served; None until the first read (baseline).
        self._last_runs: dict[str, str] | None = None

    def invalidate_commands(self) -> None:
        """Forget the cached allowed commands (the page just changed them)."""
        self._commands_cache = None

    def invalidate_contracts(self) -> None:
        """Forget the cached tool schedules (the page just acted on one)."""
        self._contract_cache = {}

    async def view(self, ctx: ProviderContext) -> dict[str, Any]:
        """The page's rows and facts (see README.md); a failing source is one error row."""
        nudge_setup(status_cache_for(ctx.setup), datetime.now(UTC))
        items, check, commands, waits, (setup, tools) = await asyncio.gather(
            read_items(),
            read_check(),
            self._commands(),
            read_waits(ctx.daemon),
            read_setup(ctx.setup),
        )
        platform = "windows" if sys.platform == "win32" else "linux"
        names = contract_tools()
        schedules = await asyncio.gather(*(self._contract(tool, names[tool]) for tool in tools))
        rows = merge_rows(
            Sources(
                items=items,
                waits=waits,
                contracts=dict(zip(tools, schedules, strict=True)),
                setup=setup,
                approval_state=commands["state"],
                tool_names=names,
                platform=platform,
            )
        )
        # With the list down there are no runs to compare: keep the old baseline.
        if isinstance(items, list):
            self._record_runs(ctx, rows)
        return {
            "rows": rows,
            "check": check,
            "approval": {
                "state": commands["state"],
                "approved_at": commands["approved_at"],
                "error": commands["error"],
            },
            "commands": commands["commands"],
            "caps": read_caps(ctx.repo_root),
            "platform": platform,
            "failed_sources": [
                r["key"].removeprefix(ERROR_PREFIX) for r in rows if r["kind"] == "error"
            ],
        }

    async def advanced(self, ctx: ProviderContext) -> dict[str, Any]:
        """The allowed commands, the tool CLIs, which items use each command, and the caps."""
        commands, items = await asyncio.gather(read_commands(), read_items())
        listed = items if isinstance(items, list) else None
        return advanced_payload(commands, listed, read_caps(ctx.repo_root))

    async def _commands(self) -> dict[str, Any]:
        cached = self._commands_cache
        if cached is None or time.monotonic() - cached[0] >= COMMANDS_TTL_S:
            cached = self._commands_cache = (time.monotonic(), await read_commands())
        return cached[1]

    async def _contract(self, tool: str, name: str) -> list[dict] | SourceError:
        cached = self._contract_cache.get(tool)
        if cached is None or time.monotonic() - cached[0] >= CONTRACT_TTL_S:
            cached = self._contract_cache[tool] = (
                time.monotonic(),
                await read_contract(tool, name),
            )
        return cached[1]

    def _record_runs(self, ctx: ProviderContext, rows: list[dict[str, Any]]) -> None:
        """Write an activity row for each item whose newest run differs from the last served."""
        seen = {
            row["item_id"]: row["last_run"]
            for row in rows
            if row["kind"] == "row" and row["source"] in RUN_SOURCES and row["last_run"]
        }
        if self._last_runs is not None:
            by_item = {row["item_id"]: row for row in rows if row["kind"] == "row"}
            for item_id, run in seen.items():
                if self._last_runs.get(item_id) != run["at"] and run.get("result"):
                    row = by_item[item_id]
                    label = row["name"] or row["trigger_words"]
                    ctx.activity.record(run["result"], f"{label}: {run.get('reason') or ''}")
        self._last_runs = {item_id: run["at"] for item_id, run in seen.items()}


PROVIDER = SchedulerProvider()
