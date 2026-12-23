"""A tool page's Status part: setup's check row, its scheduled task and the registry's facts.

`setup status --json` runs every tool's check (seconds), so the console reads it through the
one cache in `signal_console.setup_snapshot` (no TTL: it holds a snapshot and refreshes in the
background). A forced read (Check again) re-reads just that tool.
"""

from pathlib import Path
from typing import Any

from signal_console.server.tool_pages.frame.contract import ToolReadError
from signal_console.server.tool_pages.frame.log_files import log_file
from signal_console.server.tool_pages.frame.registry import ToolFacts, load_registry
from signal_console.setup_cli import SetupRunner
from signal_console.setup_snapshot import StatusSnapshot, status_cache_for
from signal_console.tool_switches import SetupFailed


def shown_words(row: dict[str, Any]) -> str:
    """How the row reads on the page: the same rule as the web's `shownHealth`."""
    if row.get("state") == "not_set_up":
        return "Not set up"
    if not row.get("active", True):
        return "Off"
    if not row.get("wired", True):
        return "Set up, not added to Claude Code yet"
    return "Down" if row.get("state") == "down" else "Active"


def status_data(
    tool: str, snapshot: StatusSnapshot, facts: ToolFacts | None, repo_root: Path
) -> dict[str, Any]:
    """The page's status part for one tool: the check row, registry facts, scheduled task,
    state folder and log."""
    row = next((r for r in snapshot.rows if r.get("id") == tool), None)
    task = next((t for t in snapshot.autostart if t.get("tool") == tool), None)
    state_folder = repo_root / "tools" / tool / ".state"
    return {
        "row": row,
        "checked_at": snapshot.checked_at,
        "mcp": list(facts.mcp) if facts else [],
        "hooks": list(facts.hooks) if facts else [],
        "autostart": _autostart(task),
        "autostart_error": snapshot.autostart_error,
        "state_folder": f"tools/{tool}/.state" if state_folder.is_dir() else None,
        "log": log_file(tool, repo_root),
    }


def _autostart(task: dict[str, Any] | None) -> dict[str, Any] | None:
    """A scheduled task's row trimmed to what the page shows: its name, state and when it runs."""
    if task is None:
        return None
    keys = ("state", "running", "next_run", "last_run", "last_result", "when")
    row = {key: task.get(key) for key in keys}
    # The page names the task itself (`Signal mail digest`), not its tool ("name" is the tool's).
    row["name"] = task.get("task") or task.get("name")
    return row


async def read_status(
    runner: SetupRunner, tool: str, repo_root: Path, *, force: bool = False
) -> dict[str, Any]:
    """The `status` part's data, through the runner's cache.

    Raises:
        ToolReadError: Setup's status or the tool registry couldn't be read.
    """
    try:
        snapshot = await status_cache_for(runner).snapshot(
            force=force, tools=[tool] if force else None
        )
        facts = load_registry().get(tool)
    except SetupFailed as error:
        raise ToolReadError(f"couldn't read setup's status: {error}") from error
    except (OSError, ValueError, KeyError) as error:
        raise ToolReadError("couldn't read the tool registry (tools.json)") from error
    return status_data(tool, snapshot, facts, repo_root)
