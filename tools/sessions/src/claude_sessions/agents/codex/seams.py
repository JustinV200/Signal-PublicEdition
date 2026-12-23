"""What Codex shares with OpenCode: the tool gate and Signal's MCP servers, and the deps an
adapter runs on (tests pass fakes through CodexDeps).
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from claude_sessions.agents.acp.opencode.launch_env import mcp_env
from claude_sessions.agents.adapter import CallLogger, LaunchSpec, ToolCall, ToolCallDecider
from claude_sessions.agents.mcp_servers import signal_mcp_servers
from claude_sessions.agents.tool_gate import ToolGate
from claude_sessions.roles import HELPER_ROLES, MAIN_ROLE, RoleLimits, limits_for


class Gate(Protocol):
    """agents.tool_gate.ToolGate, or a test's stand-in."""

    async def allows(self, call: ToolCall, paths: tuple[Path, ...]) -> bool: ...


GateFactory = Callable[[LaunchSpec, RoleLimits, ToolCallDecider, CallLogger | None], Gate]
# spec -> server name -> {"command", "args", "env"}.
ServersFor = Callable[[LaunchSpec], Mapping[str, Mapping]]


def tool_gate(
    spec: LaunchSpec, limits: RoleLimits, decide: ToolCallDecider, log_call: CallLogger | None
) -> Gate:
    """The gate of one session."""
    return ToolGate(spec, limits, decide, log_call)


def signal_servers(spec: LaunchSpec) -> Mapping[str, Mapping]:
    """Signal's own servers, never the folder's: main gets those its role names, a helper
    none (it is refused them), every other agent the sessions one, as local agents do."""
    names = () if spec.role in HELPER_ROLES else ("sessions",)
    if spec.role == MAIN_ROLE:
        allowed = limits_for(spec.role).allowed or ()
        names = tuple(dict.fromkeys(a.split("__")[1] for a in allowed if a.startswith("mcp__")))
    desktop = mcp_env()
    return {
        name: {**server, "env": {**server.get("env", {}), **desktop}}
        for name, server in signal_mcp_servers(names).items()
    }


@dataclass(frozen=True)
class CodexDeps:
    """What an adapter runs on; the defaults are the real ones.

    Attributes:
        codex: The CLI's path.
        gate: Builds the gate of one session.
        servers: The MCP servers of one session.
        extra_argv: More arguments for app-server (the real-CLI test points it at a
            stand-in model server with them).
        control_timeout_s: How long a control call may take.
        status_timeout_s: How long a look at sign-in and models may take in all; the
            Claude and Local rows wait for it.
        stop_grace_s: How long a stopped turn may take to end before Codex is closed.
    """

    codex: tuple[str, ...] = ("codex",)
    gate: GateFactory = tool_gate
    servers: ServersFor = signal_servers
    extra_argv: tuple[str, ...] = ()
    control_timeout_s: float = 90.0
    status_timeout_s: float = 10.0
    stop_grace_s: float = 30.0
