"""signal_rooms.membership.report.collect: read the facts a report is built from.

Every name is checked against the report schema and dropped if it fails, so one odd skill folder
can never make the whole report invalid. Slow (10 s or more): call it from a worker thread.
"""

from pathlib import Path
from typing import Any

from signal_rooms.checks import Check
from signal_rooms.membership.report import schema
from signal_rooms.membership.report.collect.background import (
    BackgroundCollector,
    Start,
    start_thread,
)
from signal_rooms.membership.report.collect.claude import claude_info
from signal_rooms.membership.report.collect.machine import computer
from signal_rooms.membership.report.collect.signal_tools import (
    active_tools,
    mcp_server_names,
    skill_names,
)

__all__ = ["BackgroundCollector", "Start", "collect_facts", "start_thread"]


def collect_facts(disk_of: Path) -> dict[str, Any]:
    """`tools` (id, name), `computer`, `claude`, `skills` and `mcp_servers`, cleaned and capped."""
    machine, claude = computer(disk_of), claude_info()
    return {
        "tools": _clean_tools(active_tools()),
        "computer": _clean_computer(machine),
        "claude": {**claude, "plan": _or_none(schema.PLAN_NAME, claude["plan"])},
        "skills": _clean_names(skill_names(), schema.MAX_SKILLS),
        "mcp_servers": _clean_names(mcp_server_names(), schema.MAX_SERVERS),
    }


def _or_none(check: Check, value: Any) -> Any:
    """`value` if it passes, else None (unknown)."""
    return None if check(value) else value


def _clean_tools(tools: list[dict[str, Any]]) -> list[dict[str, str]]:
    kept = {
        tool["id"]: {"id": tool["id"], "name": tool["name"]}
        for tool in tools
        if not schema.TOOL_ID(tool["id"]) and not schema.TOOL_NAME(tool["name"])
    }
    return list(kept.values())[: schema.MAX_TOOLS]


def _clean_names(names: list[str], cap: int) -> list[str]:
    """Valid names only. One with `/`, `\\` or `@` could be a path or an email address."""
    safe = {n for n in names if not schema.ENTRY_NAME(n) and not set(n) & set("/\\@")}
    return sorted(safe)[:cap]


def _clean_computer(found: dict[str, Any]) -> dict[str, Any]:
    gpus = [
        {"name": gpu["name"], "vram_gb": _or_none(schema.GIGABYTES, gpu["vram_gb"])}
        for gpu in found["gpus"]
        if not schema.HARDWARE_NAME(gpu["name"])
    ]
    return {
        "os": _or_none(schema.OS_NAME, found["os"]),
        "cpu": _or_none(schema.HARDWARE_NAME, found["cpu"]),
        "cores": _or_none(schema.CORES, found["cores"]),
        "ram_gb": _or_none(schema.GIGABYTES, found["ram_gb"]),
        "gpus": gpus[: schema.MAX_GPUS],
        "disk_gb": _or_none(schema.GIGABYTES, found["disk_gb"]),
        "disk_free_gb": _or_none(schema.GIGABYTES, found["disk_free_gb"]),
    }
