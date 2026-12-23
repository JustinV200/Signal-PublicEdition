"""tasks: the console's Tasks page data, derived from the agent tree (plan D3)."""

from typing import Any

from claude_sessions.ipc.ops.spec import OpContext, OpSpec


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Return one task per manager: active, queued, done, needsYou and overallPct."""
    # Imported here: op specs load in the client too, which never imports the daemon.
    # A top-level import also loops back through daemon.dispatch into the half-loaded registry.
    from claude_sessions.daemon.tasks import derive_tasks

    return derive_tasks(ctx.manager.tree())


OP = OpSpec("tasks", (), handle)
