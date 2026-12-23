"""remove_check: what closing a manager would cancel or leave behind (read only; Home's confirm)."""

import asyncio
import logging
from typing import Any

from claude_sessions.ipc.ops.args import ID
from claude_sessions.ipc.ops.spec import OpContext, OpSpec

logger = logging.getLogger(__name__)


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Counts of running subagents and open waits, plus the worktree's uncommitted/unlanded work.

    Raises:
        SessionError: No such agent, or it is main.
    """
    # Imported here: clients load op specs without the daemon's code or the SDK.
    from claude_sessions.daemon.session import AgentRole, SessionError
    from claude_sessions.daemon.tree.activity import is_subagent_running
    from claude_sessions.repos.worktrees import WorktreeError, worktree_work

    agent_id = args["id"]
    if ctx.manager.session(agent_id).record.role is AgentRole.MAIN:
        raise SessionError("Main can't be removed; it stays up while the console runs.")
    node = next(n for n in ctx.manager.tree()["managers"] if n["id"] == agent_id)
    now = ctx.manager.clock()
    reply: dict[str, Any] = {
        "id": agent_id,
        "name": node["name"],
        "pinned": node["pinned"],
        "subagents_running": sum(
            is_subagent_running(sub, node["is_live"], now) for sub in node["subagents"]
        ),
        "waits": len(node["waits"]),
        "has_worktree": bool(node["worktree"]),
        "uncommitted": None,
        "unlanded_commits": None,
        "branch": None,
        "target": None,
    }
    if node["worktree"]:
        try:
            work = await asyncio.to_thread(worktree_work, node["worktree"], ctx.manager.repo_roots)
        except WorktreeError as error:
            logger.warning("Couldn't inspect worktree of %s: %s", agent_id, error)
        else:
            reply.update(
                uncommitted=work.is_dirty,
                unlanded_commits=work.unlanded_commits,
                branch=work.branch,
                target=work.target,
            )
    return reply


OP = OpSpec("remove_check", (ID,), handle)
