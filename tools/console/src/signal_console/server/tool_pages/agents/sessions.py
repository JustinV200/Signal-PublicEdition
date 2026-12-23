"""The sessions page's data: each agent's details the live event stream leaves out.

The page's rows (state, percent, context, cost) come live from the SSE feed. The stream
drops the worktree path on purpose (the phone must never see it) and the console's page
parse drops `next_step`, `pending_approval` and `updated_at`, so `view` returns those per
agent from the daemon's `tree` op. `advanced` counts the agents on record and reads the
handoff threshold from setup's settings for the `agents` tool.
"""

import re
from typing import Any

from signal_console.agents import DaemonError
from signal_console.server.tool_pages.frame import (
    ProviderContext,
    ToolReadError,
    read_settings,
)
from signal_console.setup_cli import SetupRequestError
from signal_console.tool_switches import SetupFailed

WORKTREES_FOLDER = ".claude/worktrees"
HANDOFF_SETTING = "context-handoff-percent"
HANDOFF_TOOL = "agents"
_PATH_SEPARATORS = re.compile(r"[\\/]+")


class SessionsProvider:
    """Provides the sessions page."""

    tool = "sessions"

    async def view(self, ctx: ProviderContext) -> dict[str, Any]:
        """`{agents: {id: {worktree, worktree_folder, next_step, pending_approval, updated_at}}}`.

        Raises:
            ToolReadError: The daemon isn't answering.
        """
        tree = await _daemon(ctx, "tree")
        nodes = [tree.get("main"), *(tree.get("managers") or [])] if isinstance(tree, dict) else []
        return {"agents": {node["id"]: _details(node) for node in nodes if _is_node(node)}}

    async def advanced(self, ctx: ProviderContext) -> dict[str, Any]:
        """`{on_record, live, worktrees, handoff_pct}`; the handoff is None when unreadable.

        Raises:
            ToolReadError: The daemon isn't answering.
        """
        listed = await _daemon(ctx, "list")
        rows = listed.get("sessions") if isinstance(listed, dict) else listed
        rows = [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []
        return {
            "on_record": len(rows),
            "live": sum(1 for row in rows if row.get("is_live")),
            "worktrees": WORKTREES_FOLDER,
            "handoff_pct": await _handoff_pct(ctx),
        }


async def _daemon(ctx: ProviderContext, op: str) -> Any:
    """One daemon op; a failure becomes the page's words (the console restarts the daemon)."""
    try:
        return await ctx.daemon.call(op)
    except DaemonError as error:
        raise ToolReadError(
            "the sessions daemon isn't answering",
            fix="The console restarts it by itself within a second; Check again when it has.",
        ) from error


def _is_node(node: Any) -> bool:
    return isinstance(node, dict) and isinstance(node.get("id"), str)


def _details(node: dict[str, Any]) -> dict[str, Any]:
    """The fields of an agent node the live stream doesn't carry."""
    worktree = node.get("worktree") if isinstance(node.get("worktree"), str) else None
    folder = _PATH_SEPARATORS.split(worktree.rstrip("\\/"))[-1] if worktree else None
    return {
        "worktree": worktree or None,
        "worktree_folder": folder or None,
        "next_step": node.get("next_step") or "",
        "pending_approval": node.get("pending_approval") or None,
        "updated_at": node.get("updated_at") or None,
    }


async def _handoff_pct(ctx: ProviderContext) -> int | None:
    """The handoff threshold, or None on any failure (it only fills a line in Advanced)."""
    try:
        rows = await read_settings(ctx.setup, HANDOFF_TOOL)
        value = next(row["value"] for row in rows if row.get("id") == HANDOFF_SETTING)
        return int(value)
    except (
        SetupFailed,
        SetupRequestError,
        OSError,
        StopIteration,
        KeyError,
        TypeError,
        ValueError,
    ):
        return None


PROVIDER = SessionsProvider()
