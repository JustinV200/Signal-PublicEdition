"""Each way a private agent's words could get out, one case for each."""

import logging
from pathlib import Path

import pytest
import pytest_asyncio
from support.private_jobs import CANARY, job_args

from claude_sessions.daemon.auto_close.eligibility import CloseFacts, close_blocker
from claude_sessions.daemon.main_relay import relay_to_main
from claude_sessions.ipc import DaemonRequestError
from claude_sessions.repos.worktrees import land_worktree
from claude_sessions.repos.worktrees.land import NEEDS_YOU

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def job(fake_adapter_daemon, server, tmp_path: Path):
    """The daemon with one ordinary manager and one private job, both done with a turn."""
    daemon = fake_adapter_daemon
    ordinary = await daemon.call("create_manager", repo=str(tmp_path), prompt="hello")
    await daemon.wait_for_state(ordinary["id"], "idle")
    made = await daemon.call("private_start", **job_args(tmp_path))
    await daemon.wait_for_state(made["id"], "idle")
    return daemon, made["id"], ordinary["id"]


@pytest.mark.parametrize(
    ("op", "args"),
    [("status", {}), ("list", {}), ("tree", {})],
    ids=["status", "list", "tree"],
)
async def test_each_way_out(job, op: str, args: dict) -> None:
    daemon, private_id, ordinary_id = job
    if op == "status":
        args = {"id": private_id, "last_n": 10}
    reply = await daemon.call(op, **args, sender=ordinary_id)

    assert CANARY not in str(reply)
    assert "private" in str(reply) and private_id in str(reply)
    assert CANARY in str(await daemon.call(op, **args))  # The console still sees it.


async def test_the_task_mirror_leaves_it_out(job) -> None:
    daemon, private_id, ordinary_id = job
    tasks = await daemon.call("tasks")
    assert CANARY not in str(tasks) and private_id not in str(tasks)
    assert ordinary_id in str(tasks)


@pytest.mark.parametrize("client", ["voice", "rcs", "other"])
async def test_other_subscribers_are_not_told_of_it(job, client: str) -> None:
    daemon, private_id, ordinary_id = job
    stream = daemon.subscribe(client)
    lines = [await anext(stream) for _ in range(2)]  # The tree and the one ordinary history.
    await daemon.call("send", id=private_id, prompt=CANARY)
    await daemon.wait_for_state(private_id, "idle")
    await daemon.call("send", id=ordinary_id, prompt="marker")
    while "marker" not in str(lines[-1]):
        lines.append(await anext(stream))
    await stream.aclose()

    assert CANARY not in str(lines) and private_id not in str(lines)


async def test_the_console_is_told_and_every_event_is_flagged(job) -> None:
    daemon, private_id, _ = job
    stream = daemon.subscribe("console")
    lines = [await anext(stream) for _ in range(3)]
    await stream.aclose()

    assert CANARY in str(lines)
    assert all(line.get("private") for line in lines if line.get("agent") == private_id)


async def test_voice_notes_say_only_that_a_private_job_did_something(job) -> None:
    daemon, private_id, _ = job
    texts = await daemon.drain_notes()
    assert "A private job finished." in texts
    assert CANARY not in str([(note.source, note.text) for note in daemon.hub.notes])


async def test_its_failure_reaches_no_log_or_note(job, caplog: pytest.LogCaptureFixture) -> None:
    daemon, private_id, _ = job
    caplog.set_level(logging.INFO, logger="claude_sessions")

    async def fail(prompt: str) -> None:
        raise RuntimeError(f"the model choked on {CANARY}")

    daemon.adapter.sessions[-1].send = fail
    with pytest.raises(DaemonRequestError):  # The console is told why, and only it.
        await daemon.call("send", id=private_id, prompt="again")
    await daemon.wait_for_state(private_id, "error")

    assert CANARY not in caplog.text
    assert CANARY not in str(await daemon.drain_notes())


async def test_a_stop_whose_close_fails_logs_none_of_it(
    job, caplog: pytest.LogCaptureFixture
) -> None:
    daemon, private_id, _ = job

    async def fail() -> None:
        raise RuntimeError(f"the model choked on {CANARY}")

    daemon.adapter.sessions[-1].close = fail
    await daemon.call("stop", id=private_id)

    assert "Closing session" in caplog.text and CANARY not in caplog.text


async def test_main_is_not_told_of_its_questions_and_calls(job) -> None:
    daemon, private_id, _ = job
    sent: list[str] = []

    async def send(agent_id: str, prompt: str) -> None:
        sent.append(prompt)

    daemon.manager.send = send
    event = {"type": "approval", "agent": private_id, "id": "a-00000000"}
    await relay_to_main(daemon.manager, event, lambda name, event: f"{name} asks")
    assert sent == []


async def test_it_is_never_closed_by_the_daemon_or_landed_by_an_agent(job) -> None:
    daemon, private_id, _ = job
    facts = CloseFacts(
        "manager", False, False, "inactive", 10**9, False, None, None, False, False, 0, 0, True
    )
    assert close_blocker(facts, 1) == "private"
    worktree = daemon.manager.session(private_id).record.worktree
    assert land_worktree(worktree, (daemon.repo_root,)).status == NEEDS_YOU


async def test_no_ordinary_agent_runs_in_its_worktree(job) -> None:
    daemon, private_id, _ = job
    worktree = daemon.manager.session(private_id).record.worktree
    with pytest.raises(DaemonRequestError, match="private"):
        await daemon.call("create_manager", repo=str(daemon.repo_root), cwd=worktree, prompt="x")


async def test_never_used_adds_nothing(fake_adapter_daemon, tmp_path: Path) -> None:
    daemon = fake_adapter_daemon
    stream = daemon.subscribe("voice")
    first = await anext(stream)
    agent = await daemon.call("create_manager", repo=str(tmp_path), prompt="hello")
    status = await daemon.wait_for_state(agent["id"], "idle")
    event = await anext(stream)
    await stream.aclose()

    for reply in (status, first, event, await daemon.call("tree"), await daemon.call("list")):
        assert "private" not in str(reply) and "waiting_for" not in str(reply)
    assert not daemon.private_file.exists()
    assert not (daemon.state_dir / "private").exists()
