"""The setup wizard's reads that the console answers from its snapshot cache, not a process.

Helper for `setup.py` (no routes). `status`, `list` and the bare task list come from
`setup_snapshot`; a write drops what it changed (`tools_of` names its tools).
"""

import json
from typing import Any

from signal_console.setup_cli import SetupRunner
from signal_console.setup_snapshot import status_cache_for
from signal_console.tool_switches import SetupFailed


def _json_lines(value: Any) -> list[str]:
    """What the setup CLI prints for a JSON answer: indented, one line per entry."""
    return json.dumps(value, indent=2).splitlines()


async def cached_lines(runner: SetupRunner, body: dict[str, Any]) -> tuple[list[str], int] | None:
    """The (lines, exit code) the cache gives for a status, list or task-list request.

    `fresh: true` in the body forces a read. None when the request isn't one of those (the
    caller runs it). A failed read answers with its reason and exit 1, like the CLI.
    """
    command, force = body.get("command"), body.get("fresh") is True
    cache = status_cache_for(runner)
    try:
        if command == "status":
            return _json_lines((await cache.snapshot(force=force)).rows), 0
        if command == "list":
            return _json_lines(await cache.list_rows(force=force)), 0
        if command == "autostart" and body.get("tool") is None:
            snapshot = await cache.snapshot(force=force)
            if snapshot.autostart_error:
                return [snapshot.autostart_error], 1
            return _json_lines(snapshot.autostart), 0
    except SetupFailed as error:
        return [str(error)], 1
    return None


def tools_of(body: dict[str, Any]) -> list[str] | None:
    """The tools a setup write names (`tool`, or a non-empty `tools` list), or None for any."""
    tool, tools = body.get("tool"), body.get("tools")
    if isinstance(tool, str):
        return [tool]
    if isinstance(tools, list) and tools and all(isinstance(t, str) for t in tools):
        return tools
    return None


ROUTES = ()  # a helper for setup.py: it serves no route
