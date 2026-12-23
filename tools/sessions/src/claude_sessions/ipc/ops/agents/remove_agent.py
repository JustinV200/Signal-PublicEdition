"""remove_agent: stop a manager and forget it (main can't be removed), then clean up its worktree.

Its open waits end too, their scheduler items deleted (the reply's "waits_cancelled").

The worktree and its branch are deleted when clean and merged, or at once for a
scratch manager's (repos.worktrees.remove_worktree, told by the record's scratch
flag); otherwise, or if the stored path fails the
ownership checks, it is kept and the reply says why. With `keep_worktree` true
(Home's Close) the worktree and branch are never touched.
"""

import asyncio
import logging
from typing import Any

from claude_sessions.ipc.ops.args import ID
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import SENDER

logger = logging.getLogger(__name__)

KEEP_WORKTREE = ArgSpec("keep_worktree", bool, is_required=False)


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Remove the agent; the reply's "worktree" says whether its worktree was deleted."""
    # Imported here: repos pulls in the SDK, and clients load op specs without it.
    from claude_sessions.daemon.room_text import WITHHELD, is_hidden_from

    status = ctx.manager.status(args["id"], 0)
    # Asked before the record is gone.
    sender = args.get(SENDER.name)
    sessions = ctx.manager.by_id()
    is_hidden = sender is not None and is_hidden_from(sessions, sender, args["id"])
    worktree, is_scratch = status["worktree"], status.get("scratch", False)
    # Removed first, so its CLI has stopped and holds no files in the worktree.
    result = await ctx.manager.remove(args["id"])
    result["waits_cancelled"] = await _cancel_waits(ctx, args["id"])
    if not worktree:
        return result
    result["worktree"] = await _clean_up(ctx, args, worktree, is_scratch)
    if is_hidden:  # Its path and the reason may be a room member's words.
        removed = result["worktree"]["removed"]
        result["worktree"] = {"removed": removed, "withheld": WITHHELD}
    return result


async def _clean_up(
    ctx: OpContext, args: dict[str, Any], worktree: str, is_scratch: bool
) -> dict[str, Any]:
    """What happened to the removed agent's worktree: {"path", "removed", "reason"}."""
    from claude_sessions.repos.worktrees import WorktreeError, remove_worktree

    if args.get("keep_worktree"):
        # The caller asked for the worktree and branch to stay: never run remove_worktree.
        return {
            "path": worktree,
            "removed": False,
            "reason": "kept: the caller asked to keep it",
        }
    roots = ctx.manager.repo_roots
    try:
        removed = await asyncio.to_thread(remove_worktree, worktree, roots, scratch=is_scratch)
        return {"path": worktree, "removed": removed.is_removed, "reason": removed.reason}
    except WorktreeError as error:
        logger.warning("Kept worktree %s of removed agent %s: %s", worktree, args["id"], error)
        return {"path": worktree, "removed": False, "reason": str(error)}


async def _cancel_waits(ctx: OpContext, agent_id: str) -> int:
    """End the removed agent's waits (spec 7.18); 0 in a daemon built without waits."""
    # Imported here: clients load op specs without the daemon's code.
    from claude_sessions.daemon.session import SessionError

    try:
        waits = ctx.manager.waits
    except SessionError:
        return 0
    return await waits.cancel_for_agent(agent_id)


OP = OpSpec("remove_agent", (ID, KEEP_WORKTREE, SENDER), handle)
