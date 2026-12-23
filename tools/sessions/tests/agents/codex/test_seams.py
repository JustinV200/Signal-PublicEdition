"""Codex on U3b's real gate and server list; skipped until U3b has landed."""

import pytest
from support.codex_harness import CodexHarness, fake_deps, only_new_processes

pytest.importorskip("claude_sessions.agents.tool_gate")

from claude_sessions.agents.adapter import LaunchSpec, ToolCall  # noqa: E402
from claude_sessions.agents.codex.seams import signal_servers, tool_gate  # noqa: E402
from claude_sessions.roles import limits_outside_claude  # noqa: E402

pytestmark = pytest.mark.asyncio


async def test_the_real_gate_judges_codex_calls(tmp_path, monkeypatch):
    only_new_processes(monkeypatch)
    deps = fake_deps(tmp_path / "fake.log", gate=tool_gate)
    codex = CodexHarness(tmp_path, deps=deps)
    await codex.start()
    try:
        outside = [{"path": "/etc/hosts", "kind": {"type": "add"}, "diff": ""}]
        secret = [{"path": ".env", "kind": {"type": "add"}, "diff": ""}]
        await codex.turn(
            {"command": {"command": "cat .env"}},
            {"patch": {"changes": secret}},
            {"command": {}},
            {"patch": {"changes": outside}},
        )
        assert [c.tool_name for c in codex.calls] == ["Bash", "Edit"]
        await codex.session.set_permission_mode("acceptEdits")
        inside = [{"path": "a.txt", "kind": {"type": "add"}, "diff": ""}]
        await codex.turn({"patch": {"changes": inside}})
        assert len(codex.calls) == 2 and codex.replies()[-1] == {"decision": "accept"}
    finally:
        await codex.close()


@pytest.mark.parametrize("role,expected", [("manager", {"sessions"}), ("main", {"sessions"})])
def test_signal_servers_reach_the_desktop(example_mcp_checkout, tmp_path, role, expected):
    spec = LaunchSpec(tmp_path, None, "default", session_id="s", role=role, agent_id="a")
    servers = signal_servers(spec)
    assert expected <= set(servers)
    assert all("XDG_DATA_HOME" in server["env"] for server in servers.values())


@pytest.mark.parametrize(
    ("role", "tool", "is_card_free"),
    [
        ("manager", "report_progress", True),
        ("manager", "start_helper", True),
        ("manager", "create_manager", False),
        ("helper", "report_progress", False),
    ],
)
async def test_a_manager_uses_signals_own_tools_without_a_card(tmp_path, role, tool, is_card_free):
    asked = []

    async def decide(call):
        asked.append(call)
        return True

    spec = LaunchSpec(tmp_path, None, "default", session_id="s", role=role, agent_id="a")
    gate = tool_gate(spec, limits_outside_claude(role), decide, None)
    is_allowed = await gate.allows(ToolCall(f"mcp__sessions__{tool}", {}, None), ())
    assert (is_allowed and not asked) is is_card_free
