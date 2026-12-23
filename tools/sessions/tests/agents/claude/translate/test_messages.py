"""ClaudeTranslator over the s04 recordings: real CLI output -> agent-neutral events."""

import itertools
import json
from pathlib import Path

import pytest
from claude_agent_sdk._internal.message_parser import parse_message

from claude_sessions.agents import (
    AgentEvent,
    AssistantText,
    Compacted,
    ContextUsage,
    PlanUsage,
    SessionIdentified,
    SubagentEvent,
    TextDelta,
    ToolUse,
    TurnEnded,
)
from claude_sessions.agents.claude import ClaudeTranslator

RECORDINGS = Path(__file__).parents[3] / "support" / "recordings"


def _translate(name: str) -> list[AgentEvent]:
    """Every event the translator makes from one recording, in order."""
    translator = ClaudeTranslator()
    lines = (RECORDINGS / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()
    return [
        event for line in lines for event in translator.translate(parse_message(json.loads(line)))
    ]


def _kinds(events: list[AgentEvent]) -> list[str]:
    """Event type names, with each run of deltas collapsed to one."""
    # PlanUsage (the recordings' rate-limit events) is covered by its own test.
    names = (type(event).__name__ for event in events if not isinstance(event, PlanUsage))
    return [name for name, _ in itertools.groupby(names)]


TURN = ["SessionIdentified", "TextDelta", "AssistantText", "ContextUsage", "TurnEnded"]


@pytest.mark.parametrize(
    ("recording", "expected_kinds"),
    [
        ("streamed_reply", TURN),
        # The interrupted turn still ends (as an error), then the client takes another.
        ("interrupt", TURN + TURN),
        (
            "subagent_turn",
            [
                *["SessionIdentified", "ToolUse", "SubagentStatus", "SubagentEvent"],
                *["SubagentStatus", "SubagentEvent", "SubagentStatus", *TURN[1:]],
            ],
        ),
        (
            "compact_and_clear",
            [
                *["SessionIdentified", "AssistantText", "ContextUsage", "TurnEnded"],
                *["SessionIdentified", "Compacted", "TurnEnded"],
                *["SessionIdentified", "AssistantText", "ContextUsage", "TurnEnded"],
                *["SessionIdentified", "TurnEnded"],
                *["SessionIdentified", "AssistantText", "ContextUsage", "TurnEnded"],
            ],
        ),
        ("error_max_turns", ["SessionIdentified", "ToolUse", "ContextUsage", "TurnEnded"]),
    ],
)
def test_recordings_translate_in_order_and_deltas_add_up(
    recording: str, expected_kinds: list[str]
) -> None:
    events = _translate(recording)

    assert _kinds(events) == expected_kinds
    # Each message's deltas add up to its whole text, which replaces them.
    for message_id, deltas in itertools.groupby(
        (event for event in events if isinstance(event, TextDelta)), key=lambda d: d.message_id
    ):
        whole = [e for e in events if isinstance(e, AssistantText) and e.message_id == message_id]
        assert "".join(delta.text for delta in deltas) == whole[0].text


def test_subagent_compaction_clear_and_failure_details() -> None:
    subagent = _translate("subagent_turn")
    agent_call = next(e for e in subagent if isinstance(e, ToolUse))
    wrapped = [e for e in subagent if isinstance(e, SubagentEvent)]
    assert agent_call.name == "Agent"
    assert {e.parent_tool_use_id for e in wrapped} == {agent_call.tool_use_id}
    # Subagent text is kept, alongside its tool call.
    kinds = [type(e.inner).__name__ for e in wrapped]
    assert kinds == ["AssistantText", "ToolUse", "AssistantText"]

    compact_and_clear = _translate("compact_and_clear")
    assert Compacted("manual", 23438, 2785) in compact_and_clear
    session_ids = [e.session_id for e in compact_and_clear if isinstance(e, SessionIdentified)]
    # /clear moves the conversation to a new session id, which resume must use.
    assert session_ids[0] != session_ids[-1]
    assert ContextUsage(23438, 1_000_000) in compact_and_clear

    ends = [e for e in _translate("interrupt") if isinstance(e, TurnEnded)]
    assert [end.is_error for end in ends] == [True, False]


@pytest.mark.parametrize(
    ("info", "expected"),
    [
        (  # Both windows, the stream's usual shape.
            {
                "status": "allowed",
                "unifiedWindows": {
                    "five_hour": {"utilization": 0.4, "resetsAt": 1000},
                    "seven_day": {"utilization": 0.67, "resetsAt": 2000},
                },
            },
            {"five_hour": (0.4, 1000), "seven_day": (0.67, 2000)},
        ),
        # A live event held only seven_day; a bad window is dropped.
        (
            {
                "unifiedWindows": {
                    "seven_day": {"utilization": 0.5, "resetsAt": 2000},
                    "five_hour": {},
                }
            },
            {"seven_day": (0.5, 2000)},
        ),
        # No unifiedWindows: the top-level single window.
        (
            {"rateLimitType": "seven_day", "utilization": 0.3, "resetsAt": 2000},
            {"seven_day": (0.3, 2000)},
        ),
        ({"status": "allowed", "resetsAt": 2000}, None),  # nothing usable
    ],
)
def test_rate_limit_event_becomes_plan_usage(info: dict, expected: dict | None) -> None:
    message = parse_message(
        {
            "type": "rate_limit_event",
            "rate_limit_info": {"status": "allowed", **info},
            "uuid": "u",
            "session_id": "s",
        }
    )

    events = ClaudeTranslator().translate(message)

    assert events == ([] if expected is None else [PlanUsage(expected)])
