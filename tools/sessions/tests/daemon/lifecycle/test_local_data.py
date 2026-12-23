"""A local agent's folder and conversation: removal, undo of an auto-close, clear, restart."""

import importlib
import os
import shutil
import sys
from pathlib import Path

import pytest

from claude_sessions.agents.adapter import LaunchSpec
from claude_sessions.agents.claude import ClaudeAdapter
from claude_sessions.config import Settings, local_agent_dir, local_agents_dir
from claude_sessions.daemon.context import clear_through_handoff, notes_in_prompt
from claude_sessions.daemon.lifecycle.local_data import UNDO_WINDOW_S, prune_closed
from claude_sessions.daemon.usage_guard import spends_usage
from claude_sessions.models import ModelChoices, ModelRef, ModelRefused, Source, rules

serving = importlib.import_module("claude_sessions.daemon.serve")
SAVED = "ses_abc123"


@pytest.fixture(autouse=True)
def _local_on(monkeypatch) -> None:
    on = ModelChoices(sources={Source.CLAUDE: True, Source.CODEX: False, Source.LOCAL: True})
    monkeypatch.setattr(rules, "load_choices", lambda: on)


async def _manager(daemon, repo: Path, model: str = "local/m1"):
    """An idle manager on `model` with a saved conversation and, when local, a folder."""
    await daemon.call("ensure_main", repo=str(repo))
    made = await daemon.call("create_manager", repo=str(repo), prompt="work")
    await daemon.wait_for_state(made["id"], "idle")
    record = daemon.manager.session(made["id"]).record
    record.model, record.claude_session_id = model, SAVED
    folder = local_agent_dir(daemon.state_dir, record.id)
    folder.mkdir(parents=True)
    (folder / "opencode.db").write_text("x")
    return record, folder


@pytest.mark.asyncio
async def test_removing_deletes_the_folder(fake_adapter_daemon, repo: Path) -> None:
    record, folder = await _manager(fake_adapter_daemon, repo)
    await fake_adapter_daemon.manager.remove(record.id)
    assert not folder.exists()


@pytest.mark.asyncio
async def test_an_auto_closed_agent_comes_back(fake_adapter_daemon, repo: Path) -> None:
    daemon = fake_adapter_daemon
    record, folder = await _manager(daemon, repo)
    await daemon.manager.remove(record.id, can_undo=True)
    assert (folder / "opencode.db").is_file()

    status = await daemon.manager.resume(SAVED, "carry on")
    await daemon.wait_for_state(record.id, "idle")

    spec = daemon.adapter.sessions[-1].spec
    assert not (folder / "closed.json").exists()  # Running again: not an undo's any more.
    assert status["id"] == record.id
    assert (spec.resume, spec.model, spec.role) == (SAVED, "local/m1", "manager")


@pytest.mark.asyncio
async def test_a_cleared_local_agent_gets_the_docs_text(
    fake_adapter_daemon, repo: Path, tmp_path: Path
) -> None:
    daemon = fake_adapter_daemon
    record, _ = await _manager(daemon, repo)
    session = daemon.manager.session(record.id)
    path = tmp_path / ".state" / "handoffs" / "doc.md"
    await clear_through_handoff(session, daemon.bus, path)
    prompt = daemon.adapter.sessions[-1].prompts[-1]
    doc = path.read_text(encoding="utf-8").strip()
    assert doc in prompt and str(path) not in prompt


@pytest.mark.asyncio
async def test_restart_resumes_a_saved_local_conversation(
    fake_adapter_daemon, repo: Path, tmp_path: Path
) -> None:
    daemon = fake_adapter_daemon
    record, _ = await _manager(daemon, repo)
    handoff = tmp_path / "doc.md"
    handoff.write_text("GOAL-TEXT", encoding="utf-8")
    record.last_handoff = str(handoff)
    daemon.adapter.sessions[-1].die()
    await daemon.wait_for_state(record.id, "error")
    await daemon.call("restart", id=record.id)
    await daemon.wait_for_state(record.id, "idle")
    assert daemon.adapter.sessions[-1].spec.resume == SAVED

    # Never saved (a crash before the first id): the doc's text is what's left.
    record.claude_session_id = "0000"
    daemon.adapter.sessions[-1].die()
    await daemon.wait_for_state(record.id, "error")
    await daemon.call("restart", id=record.id)
    await daemon.wait_for_state(record.id, "idle")
    fresh = daemon.adapter.sessions[-1]
    assert fresh.spec.resume is None and "GOAL-TEXT" in fresh.prompts[0]


@pytest.mark.asyncio
async def test_restart_resumes_a_codex_thread_after_a_clear(
    fake_adapter_daemon, repo: Path, tmp_path: Path, monkeypatch
) -> None:
    on = ModelChoices(sources={Source.CLAUDE: True, Source.CODEX: True, Source.LOCAL: True})
    monkeypatch.setattr(rules, "load_choices", lambda: on)
    daemon = fake_adapter_daemon
    record, _ = await _manager(daemon, repo, model="codex/gpt-6.2-sol")
    handoff = tmp_path / "doc.md"
    handoff.write_text("GOAL-TEXT", encoding="utf-8")
    record.last_handoff = str(handoff)
    daemon.adapter.sessions[-1].die()
    await daemon.wait_for_state(record.id, "error")
    await daemon.call("restart", id=record.id)
    await daemon.wait_for_state(record.id, "idle")
    assert daemon.adapter.sessions[-1].spec.resume == SAVED


def test_long_notes_are_cut_and_say_so() -> None:
    text = notes_in_prompt("x" * 30_000, 24_000)
    assert "x" * 24_000 in text and "x" * 24_001 not in text and "was cut" in text


def test_local_agents_spend_no_usage() -> None:
    from claude_sessions.agents.acp import AcpAdapter
    from claude_sessions.agents.acp.opencode import OpenCodeProfile

    assert not spends_usage(AcpAdapter(OpenCodeProfile(Path("state"), "opencode")))


def test_local_off_refuses_and_leaves_claude_as_it_was(tmp_path: Path, monkeypatch) -> None:
    """The adapter the real daemon builds, with today's settings (Claude only)."""
    monkeypatch.setattr(rules, "load_choices", lambda: ModelChoices())
    router = serving.choose_adapter(Settings(state_dir=tmp_path))
    assert isinstance(router.adapter_for(ModelRef(Source.CLAUDE, "opus")), ClaudeAdapter)
    spec = LaunchSpec(tmp_path, "local/m1", "default", "s", role="manager", agent_id="s-1")
    with pytest.raises(ModelRefused):
        router.open(spec, None, None)
    assert not (tmp_path / "local-agents").exists()


@pytest.mark.asyncio
async def test_only_old_closed_folders_are_pruned(tmp_path: Path, monkeypatch) -> None:
    now = 10 * UNDO_WINDOW_S
    agents = local_agents_dir(tmp_path)
    for name, age in (("old", UNDO_WINDOW_S), ("new", 60), ("live", UNDO_WINDOW_S)):
        (agents / name).mkdir(parents=True)
        closed = agents / name / "closed.json"
        closed.write_text("{}")
        os.utime(closed, (now - age, now - age))
    (agents / "running").mkdir()  # No closed.json: never Signal's to delete here.
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "closed.json").write_text("{}")
    os.utime(outside / "closed.json", (0, 0))
    if sys.platform != "win32":
        (agents / "link").symlink_to(outside, target_is_directory=True)

    real_rmtree = shutil.rmtree

    def held_open(folder):
        raise OSError("in use")

    monkeypatch.setattr(shutil, "rmtree", held_open)
    await prune_closed(tmp_path, {"live"}, now)
    assert (agents / "old.pruning").is_dir()  # Claimed, and tried again next time.
    monkeypatch.setattr(shutil, "rmtree", real_rmtree)
    await prune_closed(tmp_path, {"live"}, now)

    assert not (agents / "old").exists()
    assert all((agents / name).is_dir() for name in ("new", "live", "running"))
    assert (outside / "closed.json").is_file()
