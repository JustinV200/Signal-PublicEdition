"""update_agent: rename an agent or change its current task (repurposing a manager, spec 7.2)."""

from typing import Any

from claude_sessions.ipc.ops.agent_args import NAME
from claude_sessions.ipc.ops.args import ID
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec

# One line in the tree, but room for a sentence or two.
MAX_TASK_CHARS = 500
CURRENT_TASK = ArgSpec("current_task", str, is_required=False, max_chars=MAX_TASK_CHARS)
_CHANGEABLE = (NAME.name, CURRENT_TASK.name)


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Apply the given changes; the daemon refuses a request that changes nothing."""
    changes = {name: args[name] for name in _CHANGEABLE if name in args}
    return ctx.manager.update(args["id"], changes)


OP = OpSpec("update_agent", (ID, NAME, CURRENT_TASK), handle)
