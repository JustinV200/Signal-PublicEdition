"""commands: an agent's commands, session and prompt, with descriptions and kinds (D13).

The console's composer lists them, and the skill import refuses a name that
one of them (or one of its aliases) already takes.
"""

from dataclasses import asdict
from typing import Any

from claude_sessions.ipc.ops.args import session_id_arg
from claude_sessions.ipc.ops.spec import OpContext, OpSpec

AGENT = session_id_arg("agent")


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Return {"agent", "commands": [{name, description, kind, supported, reason, aliases}]}."""
    commands = await ctx.manager.session(args["agent"]).commands()
    return {"agent": args["agent"], "commands": [asdict(command) for command in commands]}


OP = OpSpec("commands", (AGENT,), handle)
