"""report_progress: a manager sets its own percent done and next step (spec 9, plan D3).

The values land on the agent's record (progress_pct, next_step) and are persisted;
the tasks op derives the Tasks page from them. needs_owner raises the flag, and main
is told once, in the daemon's own words.
"""

import re
from typing import Any

from claude_sessions.ipc.ops.args import ID
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import SENDER
from claude_sessions.ipc.protocol import ProtocolError

MAX_PCT = 100
# The console's Tasks page shows the next step on one line.
MAX_NEXT_CHARS = 140
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def _check_pct(value: int) -> None:
    if not 0 <= value <= MAX_PCT:
        raise ProtocolError(f"pct must be 0 to {MAX_PCT}")


def _check_next(value: str) -> None:
    if _CONTROL.search(value):
        raise ProtocolError("next must be one line")


PCT = ArgSpec("pct", int, check=_check_pct)
NEXT = ArgSpec("next", str, is_required=False, max_chars=MAX_NEXT_CHARS, check=_check_next)


NEEDS_OWNER = ArgSpec("needs_owner", bool, is_required=False)


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Record the report; a missing `next` clears the old one.

    needs_owner true always raises the flag anew. False or missing clears it only
    when the agent reports for itself, so main's report about it doesn't.
    """
    agent_id, sender = args["id"], args.get(SENDER.name)
    record = ctx.manager.session(agent_id).record
    old = record.needs_owner_at
    changes = {"progress_pct": args["pct"], "next_step": args.get("next", "")}
    if args.get(NEEDS_OWNER.name):
        changes["needs_owner_at"] = ctx.manager.next_needs_owner_at(agent_id)
    elif sender == agent_id:
        changes["needs_owner_at"] = None
    status = ctx.manager.update(agent_id, changes)
    is_changed = "needs_owner_at" in changes and (changes["needs_owner_at"] or old)
    if is_changed:
        ctx.manager.publish_needs_owner(agent_id)
    if record.needs_owner_at is not None:
        await _tell_main(ctx, agent_id, sender)
    return status


async def _tell_main(ctx: OpContext, agent_id: str, sender: str | None) -> None:
    """Tell main once that this manager needs the owner; a failed telling is tried again on the
    manager's next report."""
    # Imported here: op specs load in the client too, which never imports the daemon.
    from claude_sessions.daemon.main_relay import tell_main_needs_owner
    from claude_sessions.daemon.room_text import find_sender
    from claude_sessions.daemon.session import AgentRole

    sessions = ctx.manager.by_id()
    writer = find_sender(sessions, sender)
    is_main = writer is not None and writer.record.role is AgentRole.MAIN
    if is_main or agent_id in ctx.manager.needs_owner_told:
        return
    ctx.manager.needs_owner_told.add(agent_id)
    if not await tell_main_needs_owner(ctx.manager, agent_id):
        ctx.manager.needs_owner_told.discard(agent_id)


OP = OpSpec("report_progress", (ID, PCT, NEXT, NEEDS_OWNER, SENDER), handle)
