"""The rows of GET /api/tools/switches: each switchable tool's state and switches.

Built from `setup status --json` (set up, Active), the registry's needs and descriptions
(passed in; no `setup list` call) and the store (Show tab).
Dependents are the set-up, Active tools that need a tool, directly or
through another, as `setup active` counts them.
"""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from signal_console.tool_switches import store
from signal_console.tool_switches.defaults import (
    SHOW_TAB_DEFAULTS,
    has_active_switch,
    has_show_tab_switch,
)


def dependents_of(tool: str, needs: Mapping[str, Sequence[str]], running: set[str]) -> list[str]:
    """The tools in `running` that need `tool`, directly or through another (walk order)."""
    found: list[str] = []
    todo = [tool]
    while todo:
        current = todo.pop(0)
        for other, needed in needs.items():
            if current in needed and other != tool and other not in found:
                found.append(other)
                todo.append(other)
    return [name for name in found if name in running]


def _switch_names(tool: str) -> list[str]:
    """The switches the tool has, `active` then `showTab`."""
    return [
        name
        for name, has in (
            ("active", has_active_switch(tool)),
            ("showTab", has_show_tab_switch(tool)),
        )
        if has
    ]


def switch_rows(
    health: list[dict[str, Any]],
    needs: Mapping[str, Sequence[str]],
    descriptions: Mapping[str, str],
    path: Path,
) -> list[dict[str, Any]]:
    """One row per switchable tool in `health`, in setup's order.

    Args:
        health: `setup status --json` rows (id, name, state, active).
        needs: Each tool's needed tools, from the registry.
        descriptions: Each tool's one-line description, from the registry.
        path: The Show tab store file.
    """
    set_up = {h["id"] for h in health if h.get("state") != "not_set_up"}
    running = {h["id"] for h in health if h["id"] in set_up and h.get("active") is not False}
    return [
        {
            "id": row["id"],
            "name": row.get("name", row["id"]),
            "description": descriptions.get(row["id"], ""),
            "setUp": row["id"] in set_up,
            "active": row.get("active") is not False,
            "showTab": store.show_tab(path, row["id"]),
            "needs": list(needs.get(row["id"], [])),
            "dependents": dependents_of(row["id"], needs, running),
            "switches": _switch_names(row["id"]),
        }
        for row in health
        if row["id"] in SHOW_TAB_DEFAULTS
    ]
