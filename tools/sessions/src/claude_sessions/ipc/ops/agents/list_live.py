"""list_live: Claude Code sessions open elsewhere (VS Code, a terminal) that adopt can take.

The daemon's own live agents are left out: they show in Claude Code's
registry too, but are already in the tree.
"""

import asyncio
from typing import Any

from claude_sessions.ipc.ops.spec import OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import SENDER


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Every open session (pid, Claude session id, cwd, name, status, entrypoint), in pid order."""
    # Imported here: the daemon's code isn't loaded by clients reading op specs.
    from claude_sessions.daemon.adopt import ClaudeDirs, list_live_sessions, live_summary

    live = await asyncio.to_thread(list_live_sessions, ClaudeDirs.default().sessions_dir)
    ours = {agent["claude_session_id"] for agent in ctx.manager.list() if agent["is_live"]}
    summaries = [live_summary(entry) for entry in live if entry.session_id not in ours]
    sender = args.get(SENDER.name)
    return summaries if sender is None else [_withheld(ctx, sender, s) for s in summaries]


def _withheld(ctx: OpContext, sender: str, summary: dict[str, Any]) -> dict[str, Any]:
    """A session on a hidden record, or one remembered as marked (its record may be gone),
    shows only its pid and Claude id."""
    from claude_sessions.daemon.room_text import WITHHELD, find_sender, is_hidden_from, spreads

    sessions = ctx.manager.by_id()
    is_hidden = any(
        session.record.claude_session_id == summary["claude_session_id"]
        and is_hidden_from(sessions, sender, agent_id)
        for agent_id, session in sessions.items()
    )
    if not spreads(find_sender(sessions, sender)):
        is_hidden = is_hidden or ctx.manager.remembers_room_text(summary["claude_session_id"])
    if not is_hidden:
        return summary
    kept = {key: summary[key] for key in ("pid", "claude_session_id")}
    return {**kept, "withheld": WITHHELD}


OP = OpSpec("list_live", (SENDER,), handle)
