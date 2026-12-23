"""Where private mode meets helpers, switching and fallback: none of them takes a private
job's text elsewhere."""

import json
import logging
from pathlib import Path

import pytest
from support.fakes import FakeAgentSession
from support.local_kinds import Ollama
from support.openai_server import StandIn
from support.private_jobs import CANARY, MODEL, job_args

from claude_sessions.config import load_settings
from claude_sessions.daemon.fallback import trouble
from claude_sessions.daemon.helpers.start import PRIVATE_WORDS as NO_HELPERS
from claude_sessions.daemon.lifecycle import switch
from claude_sessions.daemon.session.private.job import PrivateJob
from claude_sessions.ipc import DaemonRequestError
from claude_sessions.models.rules import PRIVATE_WORDS as LOCAL_ONLY

pytestmark = pytest.mark.asyncio


async def _job(daemon, tmp_path: Path) -> str:
    made = await daemon.call("private_start", **job_args(tmp_path))
    await daemon.wait_for_state(made["id"], "idle")
    return made["id"]


async def test_it_starts_no_helpers(fake_adapter_daemon, server, tmp_path: Path) -> None:
    daemon = fake_adapter_daemon
    job = await _job(daemon, tmp_path)

    with pytest.raises(DaemonRequestError) as refused:
        await daemon.call("start_helper", sender=job, job="building", prompt="do it")

    assert NO_HELPERS in str(refused.value)
    assert len(daemon.adapter.sessions) == 1


async def test_it_cannot_move_to_a_cloud_model_and_gets_no_turn(
    fake_adapter_daemon, server, tmp_path: Path
) -> None:
    daemon = fake_adapter_daemon
    job = await _job(daemon, tmp_path)
    (session,) = daemon.adapter.sessions
    sent = list(session.prompts)

    with pytest.raises(DaemonRequestError) as refused:
        await daemon.call("switch_model", agent=job, model="opus")

    assert LOCAL_ONLY in str(refused.value)
    assert daemon.adapter.sessions == [session] and session.prompts == sent  # No notes turn.


async def test_fallback_does_not_watch_it(fake_adapter_daemon, server, tmp_path: Path) -> None:
    daemon = fake_adapter_daemon
    session = daemon.manager.session(await _job(daemon, tmp_path))
    record = session.record

    assert not trouble._is_watched(session)
    private, record.private = record.private, None  # The same agent, were it ordinary.
    assert trouble._is_watched(session)
    record.private = private
    assert isinstance(private, PrivateJob)


@pytest.mark.parametrize("new_model_fails", [False, True])
async def test_a_move_between_local_models_keeps_its_notes_and_errors_private(
    fake_adapter_daemon, model_settings: Path, tmp_path: Path, monkeypatch, caplog, new_model_fails
) -> None:
    """The notes stay in its own folder and go with it; a failure's words are never logged."""
    daemon, target = fake_adapter_daemon, f"{MODEL}-heretic"
    start = FakeAgentSession.start

    async def start_or_choke(self) -> None:
        if new_model_fails and self.spec.model == f"local/{target}":
            raise RuntimeError(f"model choked on {CANARY}")
        await start(self)

    async def passes(inputs, ref) -> None:
        return None

    monkeypatch.setattr(FakeAgentSession, "start", start_or_choke)
    monkeypatch.setattr(switch, "why_file_refused", passes)
    monkeypatch.setattr(switch, "why_not_switchable", lambda *args, **kwargs: None)
    caplog.set_level(logging.DEBUG)
    with StandIn([MODEL, target], kind=Ollama()) as server:
        pin = {"server": "ollama", "uploader": "u", "format": "gguf", "digest": "d"}
        choices = {
            "version": 1,
            "sources": {"claude": True, "local": True},
            "local": {"base_url": server.url},
            "abliterated": {"pins": {f"local/{target}": pin}},
        }
        model_settings.write_text(json.dumps(choices))
        job = await _job(daemon, tmp_path)
        session = daemon.manager.session(job)

        await daemon.call("switch_model", agent=job, model=f"local/{target}")
        await daemon.until(lambda: session.hold is None)
        await daemon.wait_for_state(job, "idle")

    assert session.record.model == f"local/{MODEL if new_model_fails else target}"
    assert CANARY not in caplog.text
    state = load_settings().state_dir
    assert [p.parent.parent.parent for p in state.rglob(f"{job}*.md")] == [state / "private"]
    await daemon.call("remove_agent", id=job)
    left = [p for p in state.rglob("*") if p.is_file()]
    assert not [p for p in left if CANARY.encode() in p.read_bytes()]
