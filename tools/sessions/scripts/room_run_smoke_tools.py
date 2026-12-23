"""What the real CLI loads for a run with picks (used by room_run_smoke.py).

No model call: the CLI reports its tools in its init message before it asks the model, so
it is started with a run's own options and a dead API address. Every tool it lists that
wasn't picked, and every unpicked one named here, has to be refused by the input hook.
"""

import asyncio
import uuid
from dataclasses import replace
from pathlib import Path
from typing import Any

from claude_agent_sdk import SystemMessage

from claude_sessions.agents import LaunchSpec
from claude_sessions.agents.claude import build_options, create_sdk_client
from claude_sessions.roles import SECURE, RoomPolicy

# Loads a picked tool's schema; a run with an MCP pick gets it too.
EXTRA = "ToolSearch"


async def loaded_tools(options: Any, home: Path) -> list[str]:
    """The tools in the init message of a CLI started with these options."""
    offline = {
        "CLAUDE_CONFIG_DIR": str(home),
        "ANTHROPIC_API_KEY": "dummy",
        "ANTHROPIC_BASE_URL": "http://127.0.0.1:9",
        "CLAUDE_CODE_MAX_RETRIES": "0",
        # These would send it to a cloud provider instead of the dead address.
        "CLAUDE_CODE_USE_BEDROCK": "",
        "CLAUDE_CODE_USE_VERTEX": "",
        "CLAUDE_CODE_USE_FOUNDRY": "",
    }
    tools: list[str] = []
    client = create_sdk_client(replace(options, env={**options.env, **offline}))
    async with asyncio.timeout(90), client:
        await client.query("hi")
        async for message in client.receive_response():
            if isinstance(message, SystemMessage) and message.subtype == "init":
                tools = message.data["tools"]
    return tools


async def _is_refused(options: Any, tool: str) -> bool:
    """Whether the run's input hook denies a call of tool."""
    hook = options.hooks["PreToolUse"][0].hooks[0]
    call = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": {}}
    output = await hook(call, None, {"signal": None})
    return output.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"


async def check(temp: Path, room: str, picks: tuple[str, ...], unpicked: tuple[str, ...]) -> str:
    """Start the CLI as a run with these picks would, and compare what it lists.

    Returns:
        Which of the two keeps the unpicked tools out: the CLI's list, or the hook.

    Raises:
        AssertionError: A picked tool isn't loaded, or an unpicked one isn't refused.
    """
    folder, home = temp / "tools", temp / "tools-home"
    folder.mkdir()
    home.mkdir()
    spec = LaunchSpec(
        folder,
        None,
        "default",
        session_id=str(uuid.uuid4()),
        role="room_request",
        agent_id=uuid.uuid4().hex,
        room=RoomPolicy(room, SECURE, picks, str(folder)),
    )
    options = build_options(spec, None)
    listed = set(await loaded_tools(options, home))
    assert set(picks) <= listed, f"picked but not loaded: {set(picks) - listed} of {sorted(listed)}"
    extra = sorted(listed - {*picks, EXTRA})
    for tool in {*extra, *unpicked}:
        assert await _is_refused(options, tool), f"the hook allows the unpicked {tool}"
    for tool in picks:
        assert not await _is_refused(options, tool), f"the hook refuses the picked {tool}"
    by_hook = sorted(set(unpicked) & listed)
    by_list = sorted(set(unpicked) - listed)
    return (
        f"loaded: {sorted(listed)}\n"
        f"   unpicked and not listed by the CLI: {by_list}\n"
        f"   unpicked but listed by the CLI, refused by the input hook: {by_hook}"
    )
