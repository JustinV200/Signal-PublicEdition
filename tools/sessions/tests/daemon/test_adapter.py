"""The daemon drives sessions through any AgentAdapter, and refuses one missing a capability."""

from pathlib import Path

import pytest
from support.fakes import FakeAdapter, FakeApprover

from claude_sessions.agents import (
    REQUIRED_CAPABILITIES,
    AdapterRefusedError,
    Capability,
    RoutingAdapter,
)
from claude_sessions.daemon.session import SessionDeps, SessionError
from claude_sessions.ipc import DaemonRequestError
from claude_sessions.models import Source
from claude_sessions.models.picks import pick_inputs


@pytest.mark.asyncio
async def test_lifecycle_runs_on_an_adapter_without_the_claude_sdk(
    fake_adapter_daemon, repo: Path
) -> None:
    session_id = (await fake_adapter_daemon.call("start", repo=str(repo), prompt="hi"))["id"]
    status = await fake_adapter_daemon.wait_for_state(session_id, "idle")
    assert status["last_texts"] == ["fake: hi"]

    await fake_adapter_daemon.call("send", id=session_id, prompt="more")
    status = await fake_adapter_daemon.wait_for_state(session_id, "idle")
    assert status["last_texts"] == ["fake: hi", "fake: more"]
    assert status["cost_usd"] == pytest.approx(0.5)

    await fake_adapter_daemon.call("stop", id=session_id)
    session = fake_adapter_daemon.adapter.sessions[0]
    assert session.prompts == ["hi", "more"] and session.is_closed


@pytest.mark.asyncio
async def test_set_model_to_another_source_refused(
    fake_adapter_daemon, repo: Path, model_settings: Path
) -> None:
    model_settings.write_text('{"version": 1, "sources": {"local": true}}', encoding="utf-8")
    session_id = (await fake_adapter_daemon.call("start", repo=str(repo), prompt="hi"))["id"]
    await fake_adapter_daemon.wait_for_state(session_id, "idle")

    with pytest.raises(DaemonRequestError, match="can't move from Claude to Local"):
        await fake_adapter_daemon.call("set_model", agent=session_id, model="local/example:0.6b")

    session = fake_adapter_daemon.manager.session(session_id)
    with pytest.raises(SessionError, match="Codex is off"):  # No op checks in front of this one.
        await session.set_model("codex/gpt")
    assert session.record.model is None


@pytest.mark.asyncio
async def test_a_source_turned_off_refuses_resume_and_keeps_the_agent(
    fake_adapter_daemon, repo: Path, model_settings: Path
) -> None:
    fake_adapter_daemon.adapter = RoutingAdapter({Source.CLAUDE: FakeAdapter()})
    await fake_adapter_daemon.crash_and_restart()
    session_id = (await fake_adapter_daemon.call("start", repo=str(repo), prompt="hi"))["id"]
    await fake_adapter_daemon.wait_for_state(session_id, "idle")
    await fake_adapter_daemon.call("stop", id=session_id)
    model_settings.write_text('{"version": 1, "sources": {"claude": false}}', encoding="utf-8")

    with pytest.raises(DaemonRequestError, match="Claude is off"):
        await fake_adapter_daemon.call("resume", session=session_id, prompt="more")

    assert (await fake_adapter_daemon.call("status", id=session_id))["state"] == "stopped"


class _LocalFake(FakeAdapter):
    """A FakeAdapter standing for the local agent: it spends nothing and keeps its models."""

    spends_usage = False

    def __init__(self) -> None:
        super().__init__()
        self.models: list[str | None] = []

    def open(self, spec, decide, ask, log_call=None):
        self.models.append(spec.model)
        return super().open(spec, decide, ask, log_call)


def _must_not_run(*args: object, **kwargs: object) -> None:
    raise AssertionError("this check must not run")


async def _route(daemon, claude: FakeAdapter, local: FakeAdapter) -> None:
    """Restart the daemon on a router over the two fakes."""
    daemon.adapter = RoutingAdapter({Source.CLAUDE: claude, Source.LOCAL: local})
    await daemon.crash_and_restart()


@pytest.mark.asyncio
async def test_a_local_manager_is_created_and_resumed_on_the_local_adapter(
    fake_adapter_daemon, repo: Path, model_settings: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def pause(args: list[str], stdin: bytes, timeout_s: float) -> bytes:
        return b'{"verdict": "pause", "code": "limit", "reason": "Used up."}'

    # Claude's usage is used up, which must not stop an agent that spends none of it.
    monkeypatch.setattr("claude_sessions.daemon.usage_guard.check.run_usage_command", pause)
    # Neither of these applies to a conversation Claude Code never held.
    for check in (
        "claude_sessions.daemon.adopt.open_elsewhere.refuse_if_open_elsewhere",
        "claude_sessions.daemon.session.room_policy.refuse_room_transcript",
    ):
        monkeypatch.setattr(check, _must_not_run)

    async def listed(url: str):  # A named local model needs a server that answers.
        return (("q:1", True),)

    monkeypatch.setattr(pick_inputs, "list_local_models", listed)
    model_settings.write_text('{"version": 1, "sources": {"local": true}}', encoding="utf-8")
    claude, local = _LocalFake(), _LocalFake()
    claude.spends_usage = True
    await _route(fake_adapter_daemon, claude, local)

    made = await fake_adapter_daemon.call(
        "create_manager", repo=str(repo), prompt="hi", model="local/q:1"
    )
    await fake_adapter_daemon.wait_for_state(made["id"], "idle")
    await fake_adapter_daemon.call("stop", id=made["id"])
    await fake_adapter_daemon.call("resume", session=made["id"], prompt="more")
    await fake_adapter_daemon.wait_for_state(made["id"], "idle")

    assert fake_adapter_daemon.manager.session(made["id"]).record.model == "local/q:1"
    assert local.models == ["q:1", "q:1"] and claude.models == []


@pytest.mark.asyncio
async def test_a_source_that_is_off_refuses_before_a_worktree_is_made(
    fake_adapter_daemon, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("claude_sessions.daemon.usage_guard.enforce_usage_guard", _must_not_run)
    monkeypatch.setattr("claude_sessions.repos.worktrees.create_worktree", _must_not_run)

    with pytest.raises(DaemonRequestError, match="Local models are off"):
        await fake_adapter_daemon.call(
            "create_manager", repo=str(repo), prompt="hi", model="local/q:1", writes_code=True
        )


@pytest.mark.asyncio
async def test_main_stays_stopped_with_its_old_conversation_when_its_source_is_off(
    fake_adapter_daemon, repo: Path, model_settings: Path
) -> None:
    daemon, claude = fake_adapter_daemon, FakeAdapter()
    await _route(daemon, claude, _LocalFake())
    await daemon.run_main_keeper()
    main = await daemon.call("ensure_main", repo=str(repo))
    await daemon.wait_for_state(main["id"], "idle")
    handoff = daemon.state_dir / "handoff.md"
    handoff.write_text("# Handoff\n", encoding="utf-8")
    record = daemon.manager.session(main["id"]).record
    record.last_handoff, old_id = str(handoff), record.claude_session_id
    watcher = daemon.bus.subscribe("test")
    model_settings.write_text('{"version": 1, "sources": {"claude": false}}', encoding="utf-8")

    claude.sessions[0].die()
    await daemon.wait_for_state(main["id"], "stopped")
    watcher.close()

    notes = [e["text"] async for e in watcher if e["type"] == "note"]
    [note] = [text for text in notes if text.startswith("Main stopped")]
    assert "Claude is off" in note and "crashed" not in note
    assert record.claude_session_id == old_id
    assert old_id in daemon.records_file.read_text(encoding="utf-8")
    assert len(claude.sessions) == 1


def test_an_adapter_missing_a_capability_is_refused_with_a_reason() -> None:
    adapter = FakeAdapter(REQUIRED_CAPABILITIES - {Capability.INTERRUPTS, Capability.STREAMING})

    with pytest.raises(AdapterRefusedError, match="doesn't support streaming output, interrupts"):
        SessionDeps(adapter, FakeApprover(), None, lambda: None, lambda: 0.0)
