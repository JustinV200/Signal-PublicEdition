"""Tests for the agentguard hook: which Agent calls are denied, and failing open."""

import io
import json
import sys

import pytest

from agentguard import hook


@pytest.fixture(autouse=True)
def _no_real_ceiling(monkeypatch, tmp_path):
    """Point the hook at a missing tmp ceiling file: tests never read the real one."""
    monkeypatch.setattr(hook, "CEILING_FILE", tmp_path / "model-ceiling.json")


def _run(monkeypatch, stdin_bytes):
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(stdin_bytes)))
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    assert hook.main() == 0
    return out.getvalue()


@pytest.mark.parametrize(
    ("tool_input", "denied"),
    [
        ({"prompt": "x"}, True),
        ({"subagent_type": "general-purpose"}, True),
        ({"subagent_type": "claude", "model": ""}, True),
        ({"subagent_type": "general-purpose", "model": "sonnet"}, False),
        ({"model": "opus"}, False),
        ({"subagent_type": "fork"}, False),
        ({"subagent_type": "Explore"}, False),
    ],
)
def test_denies_only_inheriting_calls_without_a_model(monkeypatch, tool_input, denied):
    stdin = json.dumps({"tool_name": "Agent", "tool_input": tool_input}).encode()
    out = _run(monkeypatch, stdin)
    if not denied:
        assert out == ""
        return
    decision = json.loads(out)["hookSpecificOutput"]
    assert decision["hookEventName"] == "PreToolUse"
    assert decision["permissionDecision"] == "deny"
    assert decision["permissionDecisionReason"] == hook.REASON


@pytest.mark.parametrize(
    ("tool_input", "ceiling", "agent_file", "denied_model"),
    [
        ({"subagent_type": "general-purpose", "model": "opus"}, "sonnet", None, "opus"),
        ({"subagent_type": "general-purpose", "model": "opus"}, "opus", None, None),
        ({"model": "haiku"}, "haiku", None, None),
        ({"subagent_type": "fork"}, "haiku", None, None),
        ({"subagent_type": "resume-tailor"}, "opus", "model: fable", "fable"),
        ({"subagent_type": "resume-tailor", "model": "opus"}, "opus", "model: fable", None),
        ({"subagent_type": "resume-tailor"}, "opus", "model: inherit", None),
        ({"subagent_type": "../x"}, "haiku", "model: fable", None),
    ],
)
def test_denies_a_model_above_the_ceiling(tmp_path, tool_input, ceiling, agent_file, denied_model):
    agents = tmp_path / "agents"
    agents.mkdir()
    if agent_file:
        (agents / "resume-tailor.md").write_text(f"---\nname: t\n{agent_file}\n---\nbody\n")

    reason = hook.model_problem(tool_input, ceiling, agents)

    if denied_model is None:
        assert reason is None
    else:
        assert reason == hook.CEILING_REASON.format(ceiling=ceiling, model=denied_model)


def test_main_denies_a_model_above_the_ceiling_file(monkeypatch, tmp_path):
    ceiling_file = tmp_path / "ceiling.json"
    ceiling_file.write_text('{"highest": "sonnet"}')
    monkeypatch.setattr(hook, "CEILING_FILE", ceiling_file)
    tool_input = {"subagent_type": "general-purpose", "model": "opus"}

    out = _run(monkeypatch, json.dumps({"tool_input": tool_input}).encode())

    decision = json.loads(out)["hookSpecificOutput"]
    assert decision["permissionDecision"] == "deny"
    assert "ceiling is sonnet" in decision["permissionDecisionReason"]


@pytest.mark.parametrize("stdin", [b"\xff not json", b"[]", b'{"tool_input": 5}', b""])
def test_fails_open_on_garbage(monkeypatch, stdin):
    assert _run(monkeypatch, stdin) == ""
