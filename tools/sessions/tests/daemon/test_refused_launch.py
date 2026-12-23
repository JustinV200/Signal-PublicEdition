"""A launch that can be refused changes and stops nothing: create, resume, reload."""

import asyncio
import os
import re
from pathlib import Path

import pytest
from support.fakes import FakeAdapter

from claude_sessions.agents import RoutingAdapter
from claude_sessions.agents.router import NOT_INSTALLED_WORDS
from claude_sessions.daemon.lifecycle import reload_agents
from claude_sessions.daemon.owner_start import OwnerStarts
from claude_sessions.daemon.room_mark import Cause, RoomMark
from claude_sessions.daemon.session import SessionError
from claude_sessions.ipc import DaemonRequestError
from claude_sessions.models import Source

pytestmark = pytest.mark.asyncio

CLAUDE_ID = "22222222-2222-4222-8222-222222222222"
NO_CODEX_WORDS = re.escape(NOT_INSTALLED_WORDS[Source.CODEX])  # Windows has words of its own.


def _must_not_run(*args: object, **kwargs: object) -> None:
    raise AssertionError("this must not run")


def _switch(settings: Path, source: str, is_on: bool) -> None:
    value = "true" if is_on else "false"
    settings.write_text(f'{{"version": 1, "sources": {{"{source}": {value}}}}}', encoding="utf-8")


async def _restart(daemon, adapter) -> None:
    daemon.adapter = adapter
    await daemon.crash_and_restart()


async def test_a_forced_create_on_a_missing_source_leaves_no_worktree_or_main(
    fake_adapter_daemon, repo: Path, model_settings: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    daemon = fake_adapter_daemon
    monkeypatch.setattr("claude_sessions.repos.worktrees.create_worktree", _must_not_run)
    _switch(model_settings, "codex", True)
    await _restart(daemon, RoutingAdapter({Source.CLAUDE: FakeAdapter()}))  # No Codex here.
    ask = {"repo": str(repo), "prompt": "hi", "model": "codex/gpt"}

    with pytest.raises(DaemonRequestError, match=NO_CODEX_WORDS):
        await daemon.call("create_manager", force=True, writes_code=True, **ask)
    with pytest.raises(DaemonRequestError, match=NO_CODEX_WORDS):
        await daemon.call("ensure_main", **ask)

    assert daemon.manager.all_sessions() == []
    await daemon.crash_and_restart()  # Nor was anything left on disk.
    assert daemon.manager.all_sessions() == []
    main = await daemon.call("ensure_main", repo=str(repo))  # No model is stuck on main.
    assert daemon.manager.session(main["id"]).record.model is None


async def test_a_launch_that_fails_leaves_no_adopted_record(
    fake_adapter_daemon, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def not_a_room(*args: object) -> None:
        """There is no transcript to read."""

    def broken(*args: object, **kwargs: object):
        raise OSError("no prompt file")

    daemon = fake_adapter_daemon
    monkeypatch.setattr(
        "claude_sessions.daemon.session.room_policy.refuse_room_transcript", not_a_room
    )
    monkeypatch.setattr(daemon.adapter, "open", broken)
    daemon.transcript_cwds[CLAUDE_ID] = repo

    with pytest.raises(OSError):
        await daemon.manager.resume(CLAUDE_ID, "hi")

    assert daemon.manager.all_sessions() == []


async def test_a_resume_of_a_session_open_elsewhere_leaves_no_adopted_record(
    fake_adapter_daemon, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def not_a_room(*args: object) -> None:
        """There is no transcript to read."""

    async def open_elsewhere(*args: object) -> None:
        raise SessionError("open in VS Code")

    daemon = fake_adapter_daemon
    monkeypatch.setattr(
        "claude_sessions.daemon.session.room_policy.refuse_room_transcript", not_a_room
    )
    monkeypatch.setattr(
        "claude_sessions.daemon.adopt.open_elsewhere.refuse_if_open_elsewhere", open_elsewhere
    )
    daemon.transcript_cwds[CLAUDE_ID] = repo

    with pytest.raises(SessionError, match="open in VS Code"):
        await daemon.manager.resume(CLAUDE_ID, "hi")

    assert daemon.manager.all_sessions() == []


async def test_a_refused_room_run_leaves_no_record_or_folder(
    fake_adapter_daemon, model_settings: Path
) -> None:
    daemon = fake_adapter_daemon
    state = Path(os.environ["SESSIONS_STATE_DIR"])  # Where room runs make their folders.
    _switch(model_settings, "codex", True)
    await _restart(daemon, RoutingAdapter({Source.CLAUDE: FakeAdapter()}))  # No Codex here.
    ask = {"room": "ab" * 32, "from_member": "ef" * 32, "text": "help", "picks": ["Read"]}

    with pytest.raises(DaemonRequestError, match=NO_CODEX_WORDS):
        await daemon.call("room_request", model="codex/gpt", **ask)

    await daemon.until(lambda: not daemon.manager.all_sessions())  # Cleanup follows the reply.
    await daemon.until(lambda: not list(state.glob("room_requests/*")))


async def test_a_refused_resume_does_not_mark_the_agent(
    fake_adapter_daemon, repo: Path, model_settings: Path
) -> None:
    daemon = fake_adapter_daemon
    made = await daemon.call("create_manager", repo=str(repo), prompt="hi")
    await daemon.wait_for_state(made["id"], "idle")
    await daemon.call("stop", id=made["id"])
    _switch(model_settings, "claude", False)
    mark = RoomMark(Cause.ROOM_TEXT, "ab" * 32, at=1.0)

    with pytest.raises(SessionError, match="Claude is off"):
        await daemon.manager.resume(made["id"], "text from a room", mark)

    assert daemon.manager.session(made["id"]).record.room_mark is None


@pytest.mark.parametrize("how", ["now", "next_message"])
async def test_a_reload_leaves_an_agent_whose_source_is_off_running(
    fake_adapter_daemon, repo: Path, model_settings: Path, how: str
) -> None:
    daemon = fake_adapter_daemon
    made = await daemon.call("create_manager", repo=str(repo), prompt="hi")
    await daemon.wait_for_state(made["id"], "idle")
    _switch(model_settings, "claude", False)
    session = daemon.manager.session(made["id"])

    if how == "now":
        result = await reload_agents(daemon.manager)
        [failure] = result["failed"]
        assert "Claude is off" in failure["error"]
    else:
        await reload_agents(daemon.manager, repo=str(repo))
        sent = await daemon.call("send", id=made["id"], prompt="more")
        assert "Claude is off" in sent["not_reloaded"]
        await daemon.wait_for_state(made["id"], "idle")
        assert daemon.adapter.sessions[0].prompts == ["hi", "more"]

    assert session.is_live and len(daemon.adapter.sessions) == 1


async def _refused_late(daemon, repo: Path, monkeypatch: pytest.MonkeyPatch):
    """Start a resume of an unmanaged session that waits, then is refused as open elsewhere.

    Returns:
        The waiting resume, and the event that lets it go. Later resumes aren't refused.
    """
    waiting, release = asyncio.Event(), asyncio.Event()

    async def not_a_room(*args: object) -> None:
        """There is no transcript to read."""

    async def first_is_refused(*args: object) -> None:
        if waiting.is_set():
            return
        waiting.set()
        await release.wait()
        raise SessionError("open in VS Code")

    monkeypatch.setattr(
        "claude_sessions.daemon.session.room_policy.refuse_room_transcript", not_a_room
    )
    monkeypatch.setattr(
        "claude_sessions.daemon.adopt.open_elsewhere.refuse_if_open_elsewhere", first_is_refused
    )
    daemon.transcript_cwds[CLAUDE_ID] = repo
    first = asyncio.create_task(daemon.manager.resume(CLAUDE_ID, "hi"))
    async with asyncio.timeout(5):
        await waiting.wait()
    return first, release


async def test_a_refused_resume_keeps_the_record_another_resume_launched(
    fake_adapter_daemon, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    daemon = fake_adapter_daemon
    first, release = await _refused_late(daemon, repo, monkeypatch)
    second = await daemon.manager.resume(CLAUDE_ID, "me too")
    release.set()

    with pytest.raises(SessionError, match="open in VS Code"):
        await first

    [session] = daemon.manager.all_sessions()
    assert session.record.id == second["id"] and session.is_live


async def test_a_refusal_is_still_told_when_the_record_was_removed_meanwhile(
    fake_adapter_daemon, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    daemon = fake_adapter_daemon
    first, release = await _refused_late(daemon, repo, monkeypatch)
    [session] = daemon.manager.all_sessions()
    await daemon.manager.remove(session.record.id)
    release.set()

    with pytest.raises(SessionError, match="open in VS Code"):
        await first

    assert daemon.manager.all_sessions() == []


async def test_owner_start_refuses_an_unlaunchable_model_before_the_window(
    fake_adapter_daemon, repo: Path
) -> None:
    daemon = fake_adapter_daemon
    daemon.manager.owner_starts = OwnerStarts(show=_must_not_run)
    ask = {"request": "0a" * 16, "repo": str(repo), "prompt": "hi"}

    for model in ("local/x", "\u200blocal/x"):
        with pytest.raises(DaemonRequestError, match="Local models are off|U\\+200B"):
            await daemon.call("owner_start", model=model, **ask)
