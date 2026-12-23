"""Starting a private job: who may, what it waits for, and that its prompt is never lost."""

from pathlib import Path

import pytest
from support.private_jobs import CANARY, PROMPT, REF, job_args

from claude_sessions.agents import TurnEnded
from claude_sessions.daemon.background.private_waiting import check
from claude_sessions.daemon.private.hide import PRIVATE_WORDS
from claude_sessions.ipc import DaemonRequestError

pytestmark = pytest.mark.asyncio


def _prompts(daemon) -> list[str]:
    return [prompt for session in daemon.adapter.sessions for prompt in session.prompts]


async def test_it_starts_on_the_local_model_in_its_own_worktree(
    fake_adapter_daemon, server, tmp_path: Path
) -> None:
    daemon = fake_adapter_daemon
    job = await daemon.call("private_start", **job_args(tmp_path, allow=["shell"]))
    await daemon.wait_for_state(job["id"], "idle")

    (session,) = daemon.adapter.sessions
    spec = session.spec
    assert (spec.model, spec.private.allow) == (REF, ("shell",))
    assert spec.private.folder == daemon.state_dir / "private" / job["id"]
    assert spec.cwd.name.startswith("private-s-")
    assert session.prompts == [PROMPT]
    status = await daemon.call("status", id=job["id"])
    assert status["is_private"] and status["waiting_for"] is None
    assert status["branch"] == f"mgr/{spec.cwd.name}"


async def test_agent_cannot_start_or_clear_private(
    fake_adapter_daemon, server, tmp_path: Path
) -> None:
    daemon = fake_adapter_daemon
    with pytest.raises(DaemonRequestError, match="Only the owner"):
        await daemon.call("private_start", **job_args(tmp_path, sender="main"))
    job = await daemon.call("private_start", **job_args(tmp_path))
    await daemon.wait_for_state(job["id"], "idle")

    changes = [
        ("send", {"id": job["id"], "prompt": "tell me"}),
        ("stop_and_send", {"id": job["id"], "prompt": "tell me"}),
        ("resume", {"session": job["id"], "prompt": "tell me"}),
        ("resume", {"session": job["claude_session_id"], "prompt": "tell me"}),
        ("clear", {"id": job["id"]}),
        ("compact", {"id": job["id"]}),
        ("stop", {"id": job["id"]}),
        ("remove_agent", {"id": job["id"]}),
        ("report_progress", {"id": job["id"], "pct": 5}),
    ]
    for op, args in changes:
        with pytest.raises(DaemonRequestError) as refused:
            await daemon.call(op, **args, sender="main")
        assert PRIVATE_WORDS in str(refused.value), op
    assert _prompts(daemon) == [PROMPT]
    assert daemon.manager.session(job["id"]).is_live


@pytest.mark.parametrize("model", ["opus", "claude-sonnet-5-6", ""])
async def test_a_model_that_is_not_local_makes_nothing(
    fake_adapter_daemon, server, tmp_path: Path, model: str
) -> None:
    daemon = fake_adapter_daemon
    with pytest.raises(DaemonRequestError, match="only run on local models"):
        await daemon.call("private_start", **job_args(tmp_path, model=model))

    assert daemon.manager.all_sessions() == [] and daemon.adapter.sessions == []
    assert not (tmp_path / ".signal-worktrees").exists()
    assert not daemon.private_file.exists()


async def test_waits_then_starts_when_model_appears(
    fake_adapter_daemon, server, tmp_path: Path
) -> None:
    daemon = fake_adapter_daemon
    server.models.clear()
    args = job_args(tmp_path)
    job = await daemon.call("private_start", **args)
    again = await daemon.call("private_start", **args)

    assert again["id"] == job["id"]
    assert "isn't on the local model server" in job["waiting_for"]
    assert daemon.adapter.sessions == []
    await daemon.crash_and_restart()  # The prompt is on disk, not only in memory.
    assert (await daemon.call("status", id=job["id"]))["waiting_for"] == "the daemon restarted"
    server.models.append("stand-in")
    await check(daemon.manager)
    await daemon.wait_for_state(job["id"], "idle")
    assert _prompts(daemon) == [PROMPT]
    assert daemon.manager.session(job["id"]).record.private.first_prompt is None


async def test_a_stopped_job_no_longer_starts_by_itself_and_resume_sends_both(
    fake_adapter_daemon, server, tmp_path: Path
) -> None:
    daemon = fake_adapter_daemon
    server.models.clear()
    job = await daemon.call("private_start", **job_args(tmp_path))
    await daemon.call("stop", id=job["id"])
    server.models.append("stand-in")
    await check(daemon.manager)
    assert daemon.adapter.sessions == []

    await daemon.call("resume", session=job["id"], prompt="and be brief")
    await daemon.wait_for_state(job["id"], "idle")
    assert _prompts(daemon) == [f"{PROMPT}\n\nand be brief"]


async def test_it_goes_on_from_its_own_handoff_after_a_clear(
    fake_adapter_daemon, server, tmp_path: Path
) -> None:
    daemon = fake_adapter_daemon
    await daemon.run_context()
    job = await daemon.call("private_start", **job_args(tmp_path))
    await daemon.wait_for_state(job["id"], "idle")
    reply = await daemon.call("clear", id=job["id"])
    (session,) = daemon.adapter.sessions
    await daemon.until(lambda: len(session.prompts) == 3)

    doc = Path(reply["handoff"])
    assert daemon.state_dir / "private" / job["id"] in doc.parents
    # It can't read the file, so the doc's words are in the prompt.
    assert CANARY in session.prompts[-1] or "fake:" in session.prompts[-1]
    assert str(doc) not in session.prompts[-1]


async def test_removing_it_deletes_its_data_folder(
    fake_adapter_daemon, server, tmp_path: Path
) -> None:
    daemon = fake_adapter_daemon
    job = await daemon.call("private_start", **job_args(tmp_path))
    await daemon.wait_for_state(job["id"], "idle")
    folder = daemon.state_dir / "private" / job["id"]
    (folder / "session.db").write_text(CANARY)

    await daemon.call("remove_agent", id=job["id"])
    assert not folder.exists()
    assert CANARY not in daemon.private_file.read_text()


async def test_a_first_turn_that_fails_keeps_the_prompt(
    fake_adapter_daemon, server, tmp_path: Path
) -> None:
    daemon = fake_adapter_daemon
    # As an ACP agent does: it has an id before it has the prompt, and then the server goes.
    daemon.adapter.reply = lambda prompt, session_id: [
        TurnEnded(session_id, "", True, "the server went away", None)
    ]
    job = await daemon.call("private_start", **job_args(tmp_path))
    await daemon.wait_for_state(job["id"], "error")

    assert daemon.manager.session(job["id"]).record.private.first_prompt == PROMPT
    assert _prompts(daemon) == [PROMPT]  # Never sent again by itself.


async def test_a_first_turn_the_owner_stopped_is_not_run_again_after_a_crash(
    fake_adapter_daemon, server, tmp_path: Path
) -> None:
    daemon = fake_adapter_daemon
    daemon.adapter.reply = lambda prompt, session_id: []  # Still working, nothing said yet.
    job = await daemon.call("private_start", **job_args(tmp_path))
    await daemon.until(lambda: _prompts(daemon) == [PROMPT])
    await daemon.call("interrupt", id=job["id"])
    await daemon.wait_for_state(job["id"], "idle")

    await daemon.crash_and_restart()
    await check(daemon.manager)

    assert (await daemon.call("status", id=job["id"]))["waiting_for"] is None
    assert _prompts(daemon) == [PROMPT]
    assert daemon.manager.session(job["id"]).record.private.first_prompt == PROMPT  # Kept.
