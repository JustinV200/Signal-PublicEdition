"""Merge the four sources into the page's rows, sorted. Pure: no IO and no clock.

An error row stands in for each source that couldn't be read. Waits are skipped when the
scheduler's own list failed: with no items to join, every wait would read as "schedule gone".
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from signal_console.server.tool_pages.schedule._rows.item_rows import item_rows
from signal_console.server.tool_pages.schedule._rows.other_rows import (
    contract_rows,
    error_row,
    setup_rows,
)
from signal_console.server.tool_pages.schedule._sources import SourceError

RANK_TIMED, RANK_WATCHING, RANK_OTHER, RANK_LOGON = 0, 1, 2, 3


@dataclass(frozen=True)
class Sources:
    """What the four sources returned (a list, or the SourceError that replaced it)."""

    items: list[dict] | SourceError
    waits: list[dict] | SourceError
    contracts: Mapping[str, list[dict] | SourceError]
    setup: list[dict] | SourceError
    approval_state: str
    tool_names: Mapping[str, str]
    platform: str


def merge_rows(sources: Sources) -> list[dict[str, Any]]:
    """Every row (and error row) the page lists, in display order."""
    rows: list[dict[str, Any]] = []
    waits = sources.waits if isinstance(sources.waits, list) else []
    if isinstance(sources.items, list):
        rows += item_rows(sources.items, waits, sources.approval_state)
    else:
        rows.append(error_row("scheduler", "scheduler", "Scheduler", sources.items.words))
    if isinstance(sources.waits, SourceError):
        rows.append(error_row("agent", "sessions", "Agents", sources.waits.words))
    for tool, schedules in sources.contracts.items():
        name = sources.tool_names.get(tool, tool)
        if isinstance(schedules, SourceError):
            rows.append(error_row("tool", tool, name, schedules.words))
        else:
            rows += contract_rows(tool, name, schedules)
    if isinstance(sources.setup, SourceError):
        rows.append(error_row("setup", "setup", "Setup", sources.setup.words))
    else:
        rows += setup_rows(_without_listed_tools(sources), sources.platform)
    return sorted(rows, key=sort_key)


def _without_listed_tools(sources: Sources) -> list[dict]:
    """Setup's tasks minus those of a tool whose own schedule rows are listed.

    One task, one row, one writer. A `missing` task stays, so "Set up again" still shows, and
    so does a logon task (a startup entry, not a schedule the tool lists).
    """
    listed = {tool for tool, rows in sources.contracts.items() if isinstance(rows, list) and rows}
    return [
        task
        for task in sources.setup
        if task.get("tool") not in listed
        or task.get("state") == "missing"
        or task.get("trigger") == "logon"
    ]


def _when(row: dict[str, Any]) -> datetime | None:
    """The row's next run as an aware time (a naive one is read as local), or None."""
    if not row.get("next_run"):
        return None
    try:
        return datetime.fromisoformat(row["next_run"]).astimezone()
    except (TypeError, ValueError):
        return None


def sort_key(row: dict[str, Any]) -> tuple:
    """Logon rows last; timed rows by next run; watching and error rows; then the rest."""
    when = _when(row)
    if row.get("is_logon"):
        rank = RANK_LOGON
    elif when is not None:
        rank = RANK_TIMED
    elif row["kind"] == "error" or row.get("state") == "watching":
        rank = RANK_WATCHING
    else:
        rank = RANK_OTHER
    name = row.get("name") or row.get("trigger_words") or row.get("source_label") or ""
    stamp = when.timestamp() if rank == RANK_TIMED and when else 0.0
    return (rank, stamp, name.casefold(), row["key"])
