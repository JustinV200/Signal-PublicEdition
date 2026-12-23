"""Saved subagent transcripts read from disk, bounded, with bad files skipped."""

import json
from pathlib import Path

import pytest

from claude_sessions.repos import (
    MAX_SUBAGENT_STEPS,
    MAX_SUBAGENTS,
    read_subagent_transcripts,
)

SESSION = "11111111-aaaa"


def _assistant(*blocks: dict) -> str:
    return json.dumps({"type": "assistant", "message": {"id": "msg_1", "content": list(blocks)}})


@pytest.fixture
def config_dir(tmp_path: Path, monkeypatch) -> Path:
    """A fake config folder with one finished subagent, one broken file and a prompt line."""
    folder = tmp_path / "projects" / "C--repo" / SESSION / "subagents"
    folder.mkdir(parents=True)
    meta = {"agentType": "general-purpose", "description": "Sweep", "toolUseId": "toolu_1"}
    (folder / "agent-a1.meta.json").write_text(json.dumps({**meta, "finished": True}))
    lines = [
        json.dumps({"type": "user", "message": {"role": "user", "content": "the prompt"}}),
        _assistant({"type": "text", "text": "Looking."}, {"type": "thinking", "thinking": ""}),
        _assistant({"type": "tool_use", "id": "toolu_9", "name": "Read", "input": {"p": 1}}),
        '{"type": "assistant", "message": {"con',  # A half-written last line.
    ]
    (folder / "agent-a1.jsonl").write_text("\n".join(lines))
    (folder / "agent-bad.meta.json").write_text("{not json")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    return tmp_path


def test_saved_subagents_are_read_and_a_bad_file_is_skipped(config_dir: Path) -> None:
    (saved,) = read_subagent_transcripts(SESSION)

    assert (saved.tool_use_id, saved.kind, saved.is_finished) == (
        "toolu_1",
        "general-purpose",
        True,
    )
    assert [(step["type"], step.get("text") or step["name"]) for step in saved.steps] == [
        ("message", "Looking."),
        ("tool_use", "Read"),
    ]


def test_a_busy_session_is_capped_to_what_fits_the_tree(config_dir: Path) -> None:
    folder = config_dir / "projects" / "C--repo" / SESSION / "subagents"
    line = _assistant({"type": "text", "text": "word " * 500})
    big = "\n".join([line] * 2000)
    for number in range(30):
        (folder / f"agent-{number}.meta.json").write_text(json.dumps({"toolUseId": f"t{number}"}))
        (folder / f"agent-{number}.jsonl").write_text(big)

    saved = read_subagent_transcripts(SESSION)

    assert len(saved) == MAX_SUBAGENTS
    assert all(len(one.steps) == MAX_SUBAGENT_STEPS for one in saved)
    assert len(json.dumps([one.steps for one in saved])) < 100_000
