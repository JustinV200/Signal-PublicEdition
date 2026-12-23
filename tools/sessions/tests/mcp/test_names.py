"""What the MCP server tells the daemon about who is calling, and a decision for every tool
on whether its reply can show an agent's words."""

import pytest
from mcp import Client

from claude_sessions.config import Settings
from claude_sessions.ipc import op_registry
from claude_sessions.mcp import build_server
from claude_sessions.mcp.launch import name_sender
from claude_sessions.roles import AGENT_ID_ENV

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize(
    ("agent_id", "sender"), [("s-77", "s-77"), ("", "outside"), (None, "outside")]
)
async def test_the_server_names_its_agent(monkeypatch, agent_id, sender) -> None:
    if agent_id is None:
        monkeypatch.delenv(AGENT_ID_ENV, raising=False)
    else:
        monkeypatch.setenv(AGENT_ID_ENV, agent_id)
    calls = []

    async def daemon(op, args):
        calls.append((op, args))

    call = name_sender(daemon)
    await call("ping", {})
    await call("tree", {"sender": "forged"})
    await call("status", {"id": "s-1"})
    assert calls == [
        ("ping", {}),
        ("tree", {"sender": sender}),
        ("status", {"id": "s-1", "sender": sender}),
    ]


# Each tool's decision: the op(s) it calls, or why it shows no agent text.
TOOL_DECISIONS = {
    "list_repos": "no agent text",
    "list_sessions": "not covered: known limit",
    "start_session": "start",
    "send_to_session": "send",
    "session_status": "status",
    "resume_session": "resume",
    "stop_session": "stop",
    "list_managed_sessions": "list",
    "list_tree": "tree",
    "create_manager": "create_manager",
    "message_agent": "send",
    "stop_and_send": "stop_and_send",
    "compact_agent": "compact",
    "clear_agent": "clear",
    "remove_manager": "remove_agent",
    "list_live_sessions": "list_live",
    "adopt_session": "adopt",
    "answer_approval": "approve",
    "answer_question": "answer_question",
    "report_progress": "report_progress",
    "wait_for": "no agent text: the caller's own words",
    "cancel_wait": "cancel_wait",
}


async def test_every_mcp_tool_has_a_decision() -> None:
    async with Client(build_server(Settings(repo_roots=()), None)) as client:
        names = {tool.name for tool in (await client.list_tools()).tools}
    assert names == set(TOOL_DECISIONS)
    ops = op_registry()
    for decision in TOOL_DECISIONS.values():
        if decision in ops:
            assert "sender" in {arg.name for arg in ops[decision].args}, decision
