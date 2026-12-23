"""add_sender: names the agent a request comes from, for the ops that ask.

The sessions MCP server and the CLI fill it in from SIGNAL_AGENT_ID, so no model
can leave it out. It reads the op registry, so a new op with a sender is covered.
"""

from typing import Any

from claude_sessions.ipc.ops import op_registry

# What an MCP server with no agent id sends: no agent has it, so it marks nothing and
# sees no marked agent's text.
OUTSIDE_SENDER = "outside"


def add_sender(op: str, args: dict[str, Any], sender: str) -> dict[str, Any]:
    """args with `sender` set when the op takes one, replacing any already there.

    Args:
        op: The daemon op.
        args: The request's arguments.
        sender: The agent's id, or OUTSIDE_SENDER.
    """
    spec = op_registry().get(op)
    if spec is None or not any(arg.name == "sender" for arg in spec.args):
        return args
    return {**args, "sender": sender}
