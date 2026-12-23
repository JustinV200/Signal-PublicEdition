"""Replace one source's rows in tasks.json, leaving every other row alone.

The console mirrors the sessions daemon's manager tasks in as source "agents"
(plan D3): each poll swaps the whole agents set; rows of any other source are left alone.
"""

import logging
from collections.abc import Iterable
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

from signal_jsonstate import state_lock

from signal_tasks.model import Task, TaskError, task_from_dict
from signal_tasks.prune import prune
from signal_tasks.store import lock_path, read_tasks, write_tasks

log = logging.getLogger(__name__)


def mirror_source(path: Path, source: str, rows: Iterable[Any], now: datetime) -> int:
    """Make `source`'s rows in `path` exactly `rows`; other sources' rows are kept.

    Args:
        path: tasks.json.
        source: The owner tag to stamp on `rows` and to replace ("agents").
        rows: tasks.json-shaped dicts (id, name, pct, status, next, you, updated_at).
            A row that breaks a field rule, or whose id another source holds, is skipped.
        now: The current time (aware).

    Returns:
        How many rows were mirrored.

    Raises:
        StateFileError: The file couldn't be locked, read or written.
    """
    with state_lock(lock_path(path)):
        existing = list(read_tasks(path).tasks)
        others = [task for task in existing if task.source != source]
        taken = {task.id for task in others}
        mirrored = _valid_rows(source, rows, taken, now)
        merged = [*others, *mirrored]
        # Skip identical writes, so a quiet poll doesn't touch the file every few seconds.
        # Compare after pruning (as write_tasks does), or an old done row is re-added and
        # pruned on every poll, rewriting the file forever.
        if prune(merged, now) != existing:
            write_tasks(path, merged, now)
    return len(mirrored)


def _valid_rows(source: str, rows: Iterable[Any], taken: set[str], now: datetime) -> list[Task]:
    tasks: list[Task] = []
    for raw in rows:
        try:
            task = task_from_dict(raw)
        except TaskError as error:
            log.warning("skipping a bad %s task: %s", source, error)
            continue
        if task.id in taken:
            log.warning("skipping %s task %r: another source has that id", source, task.id)
            continue
        taken.add(task.id)
        tasks.append(replace(task, source=source, updated_at=_iso(task.updated_at, now)))
    return tasks


def _iso(value: str, now: datetime) -> str:
    """`value` if it parses as a time (prune needs one), else `now`."""
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return now.isoformat(timespec="seconds")
    return value
