"""Public API of claude_sessions.ipc.ops: the op specs, the registry that discovers them, and
AgentRequest (what creating an agent takes).

Op files live in group subpackages (ops/<group>/<op>.py) and are found by
op_registry; nothing here imports them directly.
"""

from claude_sessions.ipc.ops.agent_request import AgentRequest
from claude_sessions.ipc.ops.registry import OpRegistryError, discover_ops, op_registry
from claude_sessions.ipc.ops.spec import ArgSpec, Handler, OpContext, OpSpec

__all__ = [
    "AgentRequest",
    "ArgSpec",
    "Handler",
    "OpContext",
    "OpRegistryError",
    "OpSpec",
    "discover_ops",
    "op_registry",
]
