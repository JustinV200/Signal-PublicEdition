"""The bundled CLI itself: which built-in tools it gives a run under room full auto."""

import asyncio
from dataclasses import replace
from pathlib import Path

import pytest
from claude_agent_sdk import SystemMessage

from claude_sessions.agents import LaunchSpec
from claude_sessions.agents.claude import build_options, create_sdk_client
from claude_sessions.roles import RoomPolicy
from claude_sessions.roles.room_limits import FULL_AUTO_TOOLS


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["room_agent", "room_request"])
async def test_full_auto_gets_only_listed_builtin_tools(tmp_path: Path, role: str) -> None:
    """A new CLI version's new tool must not reach a run that other members steer."""
    room = tmp_path / "room"
    room.mkdir()
    policy = RoomPolicy("cd" * 32, "secure", (), str(room), full_auto=True)
    session_id = "11111111-1111-4111-8111-111111111111"
    spec = LaunchSpec(
        room, None, "default", session_id=session_id, role=role, agent_id="s-1", room=policy
    )
    options = build_options(spec, None)
    # The CLI reports its tools before it calls the model, so a dead address costs nothing.
    offline = {
        "CLAUDE_CONFIG_DIR": str(tmp_path / "home"),
        "ANTHROPIC_API_KEY": "dummy",
        "ANTHROPIC_BASE_URL": "http://127.0.0.1:9",
        "CLAUDE_CODE_MAX_RETRIES": "0",
        # These would send it to a cloud provider instead of the dead address.
        "CLAUDE_CODE_USE_BEDROCK": "",
        "CLAUDE_CODE_USE_VERTEX": "",
        "CLAUDE_CODE_USE_FOUNDRY": "",
    }
    tools: list[str] = []
    # Without its MCP servers: this is about the built-in set, and a test starts no servers.
    options = replace(options, mcp_servers={}, env={**options.env, **offline})
    client = create_sdk_client(options)
    async with asyncio.timeout(60), client:
        await client.query("hi")
        async for message in client.receive_response():
            if isinstance(message, SystemMessage) and message.subtype == "init":
                tools = message.data["tools"]

    assert {"Read", "Edit"} <= set(tools)
    assert set(tools) <= set(FULL_AUTO_TOOLS)
