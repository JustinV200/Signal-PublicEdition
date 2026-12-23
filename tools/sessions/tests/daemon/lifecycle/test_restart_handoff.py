"""Restart after a clear: the current conversation is resumed once it got past the handoff."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from claude_sessions.daemon.context import HANDOFF_REQUEST
from claude_sessions.roles import ROOM_PROMPT_STARTS

pytestmark = pytest.mark.asyncio

# When the transcripts' prompts are sent; a doc is dated around it.
ASKED_AT = datetime(2026, 10, 19, 12, 0, tzinfo=UTC).timestamp()


def _prompt(text: str) -> dict:
    stamp = datetime.fromtimestamp(ASKED_AT, UTC).isoformat()
    return {"type": "user", "timestamp": stamp, "message": {"role": "user", "content": text}}


def _reply(stop_reason: str = "end_turn", model: str = "claude-test") -> dict:
    content = [{"type": "text", "text": "ok"}]
    return {
        "type": "assistant",
        "message": {"model": model, "stop_reason": stop_reason, "content": content},
    }


def _write_transcript(claude_id: str, lines: list[dict]) -> None:
    """Write the conversation where the CLI would (the tests' own CLAUDE_CONFIG_DIR)."""
    folder = Path(os.environ["CLAUDE_CONFIG_DIR"]) / "projects" / "demo"
    folder.mkdir(parents=True, exist_ok=True)
    text = "".join(json.dumps(line) + "\n" for line in lines)
    (folder / f"{claude_id}.jsonl").write_text(text, encoding="utf-8")


def _write_doc(daemon, written_at: float) -> Path:
    doc = daemon.state_dir / "handoff.md"
    doc.write_text("# Handoff\n", encoding="utf-8")
    os.utime(doc, (written_at, written_at))
    return doc


async def _dead_manager(daemon, repo: Path) -> tuple[str, str]:
    """A manager whose CLI died: its agent id and current Claude session id."""
    agent_id = (await daemon.call("create_manager", repo=str(repo), prompt="work"))["id"]
    await daemon.wait_for_state(agent_id, "idle")
    daemon.adapter.sessions[0].die()
    await daemon.wait_for_state(agent_id, "error")
    return agent_id, daemon.manager.session(agent_id).record.claude_session_id


async def test_main_cleared_then_talked_is_resumed_after_a_daemon_restart(
    fake_adapter_daemon, repo: Path
) -> None:
    daemon = fake_adapter_daemon
    await daemon.run_context()
    main = await daemon.call("ensure_main", repo=str(repo))
    await daemon.wait_for_state(main["id"], "idle")
    record = daemon.manager.session(main["id"]).record
    first_conversation = record.claude_session_id
    await daemon.call("clear", id=main["id"])
    await daemon.until(lambda: record.claude_session_id != first_conversation)
    await daemon.wait_for_state(main["id"], "idle")
    await daemon.call("send", id=main["id"], prompt="said since the clear")
    await daemon.wait_for_state(main["id"], "idle")
    current = record.claude_session_id
    _write_transcript(current, [_prompt("Your conversation was cleared."), _reply()])

    await daemon.manager.stop_all()
    await daemon.crash_and_restart()
    await daemon.run_main_keeper()  # Starts the main the last daemon left.
    await daemon.until(lambda: len(daemon.adapter.sessions) == 2)
    status = await daemon.wait_for_state(main["id"], "idle")

    assert daemon.adapter.sessions[-1].spec.resume == current
    assert status["claude_session_id"] == current and status["last_handoff"]


async def test_an_agents_file_with_an_old_handoff_resumes_the_conversation(
    fake_adapter_daemon, repo: Path
) -> None:
    daemon = fake_adapter_daemon
    agent_id, current = await _dead_manager(daemon, repo)
    # As the older daemon left it: the doc of a clear made long before the latest talk.
    doc = _write_doc(daemon, ASKED_AT - 3600)
    saved = json.loads(daemon.records_file.read_text(encoding="utf-8"))
    saved["agents"][0]["last_handoff"] = str(doc)
    daemon.records_file.write_text(json.dumps(saved), encoding="utf-8")
    _write_transcript(current, [_prompt("carry on"), _reply()])

    await daemon.crash_and_restart()
    await daemon.call("restart", id=agent_id)

    assert daemon.adapter.sessions[-1].spec.resume == current


# Each: the current conversation's transcript, when the doc was written, and whether it is used.
CASES = {
    "no transcript": (None, ASKED_AT - 3600, True),
    "first turn after the clear cut off": (
        [_prompt("Your conversation was cleared."), _reply("tool_use")],
        ASKED_AT - 3600,
        False,
    ),
    "only a synthetic reply": (
        [_prompt("Your conversation was cleared."), _reply(model="<synthetic>")],
        ASKED_AT - 3600,
        True,
    ),
    "clear not reported yet": ([_prompt(HANDOFF_REQUEST), _reply()], ASKED_AT + 60, True),
    "a later handoff request failed": (
        [_prompt("work"), _reply(), _prompt(HANDOFF_REQUEST)],
        ASKED_AT - 3600,
        False,
    ),
    "resume refused": (
        [_prompt(f"{ROOM_PROMPT_STARTS[0]} hi"), _reply()],
        ASKED_AT - 3600,
        True,
    ),
}


@pytest.mark.parametrize("case", list(CASES))
async def test_the_handoff_is_used_only_when_the_conversation_cant_go_on(
    fake_adapter_daemon, repo: Path, case: str
) -> None:
    lines, written_at, uses_handoff = CASES[case]
    daemon = fake_adapter_daemon
    agent_id, current = await _dead_manager(daemon, repo)
    doc = _write_doc(daemon, written_at)
    daemon.manager.session(agent_id).record.last_handoff = str(doc)
    if lines is not None:
        _write_transcript(current, lines)

    await daemon.call("restart", id=agent_id)
    await daemon.wait_for_state(agent_id, "idle")

    fresh = daemon.adapter.sessions[-1]
    if uses_handoff:
        assert fresh.spec.resume is None and str(doc) in fresh.prompts[0]
    else:
        assert fresh.spec.resume == current
    assert len(daemon.adapter.sessions) == 2
