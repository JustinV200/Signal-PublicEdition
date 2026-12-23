"""SubagentRegistry: saved history returns after a restart and merges with live steps."""

import json
import os
import time
from pathlib import Path
from types import SimpleNamespace

from claude_sessions.daemon.tree.subagents import SubagentRegistry

SESSION = "11111111-aaaa"


def test_history_comes_back_after_a_restart_and_live_steps_are_kept(
    tmp_path: Path, monkeypatch
) -> None:
    folder = tmp_path / "projects" / "C--repo" / SESSION / "subagents"
    folder.mkdir(parents=True)
    meta = {"agentType": "general-purpose", "toolUseId": "toolu_1", "finished": True}
    (folder / "agent-a1.meta.json").write_text(json.dumps(meta))
    saved = {
        "type": "assistant",
        "message": {"id": "m", "content": [{"type": "text", "text": "Hi"}]},
    }
    (folder / "agent-a1.jsonl").write_text(json.dumps(saved))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    agent = SimpleNamespace(record=SimpleNamespace(id="s-1", claude_session_id=SESSION))
    fresh = SubagentRegistry()  # A restarted daemon: nothing seen live yet.

    (child,) = fresh.nodes(agent)

    assert (child["id"], child["state"], len(child["steps"])) == ("toolu_1", "done", 1)
    # A step that arrives live is added to the saved ones, not a second copy of the child.
    step = {"type": "message", "message_id": "m2", "text": "More"}
    live = {"type": "subagent", "agent": "s-1", "parent_tool_use_id": "toolu_1", "event": step}
    fresh.apply(live)
    (child,) = fresh.nodes(agent)
    assert child["steps"][-1] == step
    # A status for a tool call that isn't a subagent (a background Bash task) adds no node.
    fresh.apply(
        {
            "type": "subagent_status",
            "agent": "s-1",
            "tool_use_id": "bash_1",
            "status": "running",
            "summary": "",
        }
    )
    assert [one["id"] for one in fresh.nodes(agent)] == ["toolu_1"]
    # After a reload (a dropped subscription), a live step finds the saved kind and history.
    second = {"agentType": "worker", "toolUseId": "toolu_2"}
    (folder / "agent-a2.meta.json").write_text(json.dumps(second))
    (folder / "agent-a2.jsonl").write_text("")
    os.utime(folder / "agent-a2.meta.json", (time.time() + 60, time.time() + 60))  # Newer.
    fresh.reload()
    newer = {"type": "message", "message_id": "m3", "text": "Newer"}
    # The newer subagent's step comes first live, but the order stays oldest first.
    fresh.apply({**live, "parent_tool_use_id": "toolu_2", "event": newer})
    fresh.apply({**live, "event": newer})
    first, later = fresh.nodes(agent)
    assert (first["id"], later["id"]) == ("toolu_1", "toolu_2")
    assert first["kind"] == "general-purpose"
    assert [step["text"] for step in first["steps"]] == ["Hi", "Newer"]


def test_subagent_model_shown(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    agent = SimpleNamespace(record=SimpleNamespace(id="s-1", claude_session_id=SESSION))
    registry = SubagentRegistry()
    call = {"type": "tool_use", "agent": "s-1", "name": "Agent"}
    registry.apply({**call, "tool_use_id": "toolu_1", "input": {"model": "sonnet"}})
    registry.apply({**call, "tool_use_id": "toolu_2", "input": {}})

    named, unnamed = registry.nodes(agent)

    assert (named["model"], named["model_label"]) == ("sonnet", "Sonnet")
    assert (unnamed["model"], unnamed["model_label"]) == (None, "model not named")


def test_restored_subagent_has_no_label(tmp_path: Path, monkeypatch) -> None:
    folder = tmp_path / "projects" / "C--repo" / SESSION / "subagents"
    folder.mkdir(parents=True)
    meta = {"agentType": "worker", "toolUseId": "toolu_1"}
    (folder / "agent-a1.meta.json").write_text(json.dumps(meta))
    (folder / "agent-a1.jsonl").write_text("")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    agent = SimpleNamespace(record=SimpleNamespace(id="s-1", claude_session_id=SESSION))

    (child,) = SubagentRegistry().nodes(agent)

    assert (child["model"], child["model_label"]) == (None, None)
