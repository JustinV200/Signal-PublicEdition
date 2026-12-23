"""reload_tools: restart main and every manager so they pick up a tool switch (D4).

The console calls it after `setup active` changes which MCP servers are on. Each
agent keeps its id and place in the tree; busy ones reload when their turn ends.
With `repo`, only agents in that folder reload, at their next prompt.
"""

from typing import Any

from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Reload the agents; returns reloaded, deferred, skipped, failed, pending (reload_agents)."""
    # Imported here: op specs load in the client too, which never imports the daemon.
    from claude_sessions.daemon.lifecycle import reload_agents

    return await reload_agents(ctx.manager, repo=args.get("repo"))


OP = OpSpec("reload_tools", (ArgSpec("repo", str, is_required=False, max_chars=1024),), handle)
