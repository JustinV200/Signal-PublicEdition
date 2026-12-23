"""Which tools are switched off (Active off): setup's own state in .setup/active.json.

Shape: {"inactive": [tool id, ...], "enabled_tasks": {tool id: [task name, ...]}}. A tool
not listed is Active, so a tool set up before the switch existed reads as on.
`enabled_tasks` holds, per tool switched off, the autostart tasks that were enabled then:
on re-enables only those, so a task the owner had turned off (`setup autostart <tool>
off`) stays off. Setup keeps this, not the console, because setup is what
enforces it (M2 plan, D3): `setup wire` leaves these tools out (wiring.build_plan's
`inactive`) and `setup status --json` reports each row's `active`.
"""

import json
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from signal_setup import progress

ACTIVE_FILE = Path(".setup") / "active.json"
INACTIVE_KEY = "inactive"
TASKS_KEY = "enabled_tasks"


def _load(root: Path) -> dict[str, Any]:
    """The file's content as {INACTIVE_KEY: [...], TASKS_KEY: {...}}; empty when missing.

    A file that can't be read as that shape reads as none off, with a warning on stderr:
    the worst that does is a switched-off tool coming back on the next wire, never lost
    settings or data.
    """
    empty: dict[str, Any] = {INACTIVE_KEY: [], TASKS_KEY: {}}
    path = root / ACTIVE_FILE
    if not path.is_file():
        return empty
    try:
        raw = json.loads(path.read_text("utf-8"))
        ids, tasks = raw[INACTIVE_KEY], raw.get(TASKS_KEY, {})
        is_valid = (
            _is_names(ids)
            and isinstance(tasks, dict)
            and all(_is_names(names) for names in tasks.values())
        )
        if not is_valid:
            raise ValueError("not the active-state shape")
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(
            f"setup: {path} can't be read ({error}); every tool reads as Active.", file=sys.stderr
        )
        return empty
    return {INACTIVE_KEY: ids, TASKS_KEY: tasks}


def _is_names(value: Any) -> bool:
    """True for a list of strings."""
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _save(root: Path, content: dict[str, Any]) -> None:
    """Write the file atomically (progress.write_state)."""
    progress.write_state(root / ACTIVE_FILE, content)


def inactive_tools(root: Path) -> frozenset[str]:
    """The ids switched off; empty when the file is missing or unreadable (see _load)."""
    return frozenset(_load(root)[INACTIVE_KEY])


def set_active(root: Path, tool_ids: Iterable[str], is_active: bool) -> None:
    """Mark `tool_ids` Active (taken off the list, their task records dropped) or not."""
    content, ids = _load(root), set(tool_ids)
    inactive = set(content[INACTIVE_KEY])
    content[INACTIVE_KEY] = sorted(inactive - ids if is_active else inactive | ids)
    if is_active:
        content[TASKS_KEY] = {t: n for t, n in content[TASKS_KEY].items() if t not in ids}
    _save(root, content)


def enabled_tasks(root: Path, tool_id: str) -> list[str]:
    """The tasks of `tool_id` that were enabled when it was switched off ([] if none)."""
    return list(_load(root)[TASKS_KEY].get(tool_id, []))


def remember_tasks(root: Path, tool_id: str, task_names: list[str]) -> None:
    """Record the tool's enabled tasks at off, unless a record is already there.

    Kept on a second off: by then the tasks are disabled, so a new record would lose them.
    """
    content = _load(root)
    content[TASKS_KEY].setdefault(tool_id, task_names)
    _save(root, content)
