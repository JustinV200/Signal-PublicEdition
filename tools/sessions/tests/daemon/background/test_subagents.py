"""The subagents service over the s04 subagent recording: events -> bus -> registry nodes."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from claude_agent_sdk._internal.message_parser import parse_message

from claude_sessions.agents.claude import ClaudeTranslator
from claude_sessions.daemon.background.subagents import run
from claude_sessions.daemon.events import AgentPublisher, EventBus
from claude_sessions.daemon.tree.subagents import SubagentRegistry

RECORDING = Path(__file__).parents[2] / "support" / "recordings" / "subagent_turn.jsonl"
AGENT = SimpleNamespace(record=SimpleNamespace(id="s-1", claude_session_id="c-1"))


@pytest.mark.asyncio
async def test_a_recorded_subagent_run_shows_as_a_child_with_its_steps(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))  # No saved subagents to read.
    bus, registry = EventBus(), SubagentRegistry()
    service = asyncio.create_task(run(bus, registry))
    await asyncio.sleep(0)  # Let the service subscribe.
    publisher = AgentPublisher(bus, "s-1")
    translator = ClaudeTranslator()
    for line in RECORDING.read_text(encoding="utf-8").splitlines():
        for event in translator.translate(parse_message(json.loads(line))):
            publisher.publish(event)
    await asyncio.sleep(0)  # Let the service read what was published.
    await asyncio.sleep(0)

    (child,) = registry.nodes(AGENT)
    assert (child["id"], child["kind"], child["state"]) == (
        "toolu_000000000000000000000006",
        "echoer",
        "done",
    )
    assert child["progress"].startswith("The command printed")
    # Whole steps in order: its opening text, its shell call, its reply. Nothing token-streamed.
    assert [step["type"] for step in child["steps"]] == ["message", "tool_use", "message"]
    assert child["steps"][1]["name"] == "PowerShell"
    service.cancel()
