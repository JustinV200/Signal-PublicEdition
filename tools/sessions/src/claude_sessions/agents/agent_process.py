"""The marker and the close shared by adapters that run an agent CLI as a child (ACP, Codex).

Closing stdin isn't enough: a command the agent's shell started runs on. Every process of an
agent carries the marker in its environment, and closing kills whatever still has it.
"""

import asyncio

from claude_sessions.agents.jsonrpc import JsonRpcPeer
from claude_sessions.daemon.session.errors import SessionError
from claude_sessions.processes import RUN_MARKER_ENV, kill_marked


def marker_env(agent_id: str) -> dict[str, str]:
    """The environment entry that marks an agent's processes."""
    return {RUN_MARKER_ENV: agent_id}


async def close_process(peer: JsonRpcPeer, agent_id: str) -> None:
    """Close the agent's process, then kill everything still carrying its marker.

    Args:
        peer: The connection to the agent's process.
        agent_id: The marker's value.

    Raises:
        SessionError: Some of its processes are still alive.
    """
    try:
        await peer.close()
    finally:
        is_clear = await asyncio.to_thread(kill_marked, {agent_id})
    if not is_clear:
        raise SessionError(f"Processes of agent {agent_id} are still alive.")
