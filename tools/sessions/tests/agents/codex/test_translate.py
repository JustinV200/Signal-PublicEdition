import pytest

from claude_sessions.agents.codex.translate import events
from claude_sessions.agents.codex.turn import CodexTurn
from claude_sessions.agents.events import (
    AssistantText,
    ContextUsage,
    PlanUsage,
    TextDelta,
    ToolUse,
)

pytestmark = pytest.mark.asyncio


async def test_turn_streams_and_ends(codex):
    ended = await codex.turn({"say": "Hello"}, {"command": {}})
    assert codex.of(TextDelta) == [TextDelta("msg-1", "Hello")]
    assert codex.of(AssistantText) == [AssistantText("Hello", "msg-1")]
    assert codex.of(ContextUsage) == [ContextUsage(100, 1000)]
    assert [(t.name, t.input["command"]) for t in codex.of(ToolUse)] == [
        ("Bash", "/bin/bash -lc 'ls'")
    ]
    assert (ended.is_error, ended.final_text) == (False, "Hello")
    assert ended.session_total_cost_usd is None


async def test_failed_turn_has_reason(codex):
    ended = await codex.turn({"say": "partly"}, {"fail": "badRequest"})
    assert (ended.is_error, ended.error_detail, ended.final_text) == (True, "it badRequest", "")


@pytest.mark.parametrize(
    "limits",
    [None, {}, {"primary": None, "secondary": None}, {"primary": {"windowDurationMins": 5}}],
)
async def test_null_limits_emit_nothing(limits):
    assert events("account/rateLimits/updated", {"rateLimits": limits}, None) == []


async def test_limits_are_fractions_by_window():
    limits = {
        "primary": {"usedPercent": 42, "windowDurationMins": 300, "resetsAt": 10},
        "secondary": {"usedPercent": 100, "windowDurationMins": 10080, "resetsAt": None},
    }
    (usage,) = events("account/rateLimits/updated", {"rateLimits": limits}, None)
    assert usage == PlanUsage({"five_hour": (0.42, 10), "seven_day": (1.0, 0)}, "codex")


async def test_malformed_notifications_give_nothing():
    turn = CodexTurn("t")
    for method in ("item/started", "item/completed", "item/agentMessage/delta", "unknown"):
        for params in ({}, {"item": 3}, {"item": {"type": "agentMessage"}}, {"delta": 1}):
            assert events(method, params, turn) == []
