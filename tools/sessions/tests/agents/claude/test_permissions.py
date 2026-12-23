"""AskUserQuestion through the Claude adapter's can_use_tool, over s01's recordings (D8).

The asker gets the recorded questions as agent-neutral Questions, and its
answers (or a skip) come back as exactly the updated input the CLI echoed in
the recording's tool_use_result.
"""

from pathlib import Path

import pytest
from claude_agent_sdk import PermissionResultAllow, ToolPermissionContext
from support.ask_recordings import recorded_ask
from support.fakes import FakeClientFactory

from claude_sessions.agents import LaunchSpec, Question, ToolCall
from claude_sessions.agents.claude import ClaudeAdapter

pytestmark = pytest.mark.asyncio

SESSION_ID = "11111111-1111-4111-8111-111111111111"


class Owner:
    """The daemon's side: records each ask and answers with `answers`; never approves."""

    def __init__(self, answers: dict[str, str] | None) -> None:
        self.answers = answers
        self.asked: list[tuple[Question, ...]] = []
        self.decided: list[ToolCall] = []

    async def ask(self, questions: tuple[Question, ...]) -> dict[str, str] | None:
        self.asked.append(questions)
        return self.answers

    async def decide(self, call: ToolCall) -> bool:
        self.decided.append(call)
        return True


async def _ask(owner: Owner, tool_input: dict, agent_id: str | None = None):
    factory = FakeClientFactory()
    spec = LaunchSpec(Path.cwd(), None, "default", session_id=SESSION_ID)
    ClaudeAdapter(factory).open(spec, owner.decide, owner.ask)
    context = ToolPermissionContext(tool_use_id="tu1", agent_id=agent_id)
    return await factory.clients[0].options.can_use_tool("AskUserQuestion", tool_input, context)


@pytest.mark.parametrize("recording", ["ask_answered", "ask_skipped"])
async def test_the_owners_answer_or_skip_becomes_the_recorded_tool_input(recording: str) -> None:
    tool_input, recorded = recorded_ask(recording)
    # Skipped: the asker returns None and the CLI gets an empty answers map.
    owner = Owner(recorded["answers"] or None)

    result = await _ask(owner, tool_input)

    assert isinstance(result, PermissionResultAllow)
    assert result.updated_input == recorded
    assert owner.decided == []  # Never an approval, so full auto can't answer it.
    [questions] = owner.asked
    assert [q.text for q in questions] == [q["question"] for q in tool_input["questions"]]
    assert [q.is_multi_select for q in questions] == [
        q["multiSelect"] for q in tool_input["questions"]
    ]


async def test_the_recommended_option_is_read_from_claudes_label() -> None:
    tool_input, _ = recorded_ask("ask_skipped")
    tool_input["questions"][0]["options"][1]["label"] = "Blue (Recommended)"
    owner = Owner(None)

    await _ask(owner, tool_input)

    [[question]] = owner.asked
    assert question.recommended == "Blue (Recommended)"


@pytest.mark.parametrize(
    ("tool_input", "agent_id"),
    [
        (recorded_ask("ask_answered")[0], "sub-1"),  # subagents can't ask (s01 item 4)
        ({"questions": "not a list"}, None),  # malformed input can't be shown
    ],
    ids=["subagent", "malformed"],
)
async def test_an_ask_that_cant_be_routed_is_skipped(tool_input: dict, agent_id) -> None:
    owner = Owner({"anything": "yes"})

    result = await _ask(owner, tool_input, agent_id)

    assert isinstance(result, PermissionResultAllow)
    assert result.updated_input["answers"] == {}
    assert owner.decided == owner.asked == []
