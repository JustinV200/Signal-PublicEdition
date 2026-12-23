"""Fallback: a local job that couldn't run, or that its manager rejects, starts once more
elsewhere."""

import asyncio

import pytest
from support.fakes import fake_reply
from support.git_repos import git, isolate_git

from claude_sessions.agents import AssistantText, Compacted, ContextUsage, TurnEnded
from claude_sessions.daemon.fallback import fall_back, trouble
from claude_sessions.daemon.fallback import move as fallback_move
from claude_sessions.daemon.fallback.prompt import replacement_prompt
from claude_sessions.daemon.session import SessionError
from claude_sessions.daemon.session.private.job import PrivateJob
from claude_sessions.daemon.session.work import MAX_LATER_MESSAGES
from claude_sessions.ipc import DaemonRequestError
from claude_sessions.models import Source, source_of

pytestmark = pytest.mark.asyncio


def dies(prompt: str, session_id: str) -> list:
    """The server is gone: the send itself fails."""
    raise RuntimeError("server gone")


def fails(prompt: str, session_id: str) -> list:
    return [TurnEnded(session_id, "", True, "bad tool call", None)]


def fills_up(prompt: str, session_id: str) -> list:
    """Compacted once, then full again, mid-turn."""
    return [Compacted("auto", 30000, 9000), ContextUsage(31500, 32768)]


def only_local_builder(prompt: str, session_id: str) -> list:
    return dies(prompt, session_id) if "do building" in prompt else fake_reply(prompt, session_id)


async def settle(world, agent_id: str) -> None:
    await world.daemon.wait_for_state(agent_id, "stopped")


def moved(world, agent_id: str):
    record = world.session(agent_id).record
    assert source_of(record.model) is Source.CLAUDE
    assert record.work.moved_from == "local/warm"
    return record


async def local_builder(world, reply):
    parent = await world.manager()
    world.local.reply = reply
    return parent, (await world.helper(parent, model="local/warm"))["id"]


async def test_a_dying_local_builders_job_finishes_on_claude_once(
    world, monkeypatch, tmp_path
) -> None:
    isolate_git(monkeypatch, tmp_path)
    git(world.repo, "init", "-q")
    (world.repo / "seed").write_text("x\n")
    git(world.repo, "add", "seed")
    git(world.repo, "commit", "-q", "-m", "seed")
    (world.repo / "half_done.py").write_text("x = 1\n")

    parent, builder = await local_builder(world, dies)
    [report] = await world.reports(parent, 1)
    await settle(world, builder)

    assert report.startswith(f"[Signal helper {builder}] finished:")
    record = moved(world, builder)
    assert record.model_why.startswith("Moved from warm, local: it stopped")
    [prompt] = world.heard(builder)  # The new conversation.
    assert "do building" in prompt and "git status --short" in prompt
    assert "half_done.py" in prompt
    node = (await world.daemon.call("tree"))["managers"][1]
    assert node["moved_why"] == record.model_why
    assert len(await world.reports(parent, 1)) == 1
    assert world.session(parent).record.work.builders[-1] == record.model


async def test_the_second_failure_is_reported(world) -> None:
    world.claude.reply = only_local_builder
    parent, builder = await local_builder(world, dies)
    [report] = await world.reports(parent, 1)

    assert report.startswith(f"[Signal helper {builder}] failed:")
    moved(world, builder)
    with pytest.raises(SessionError, match="already moved"):
        await fall_back(world.daemon.manager, builder, "again")


async def test_a_turn_that_fails_twice_moves(world) -> None:
    parent, builder = await local_builder(world, fails)
    [report] = await world.reports(parent, 1)

    record = moved(world, builder)
    assert "it failed twice: bad tool call" in record.model_why
    assert "finished:" in report
    local = [p for s in world.local.sessions for p in s.prompts]
    assert len(local) == 2 and local[1].startswith("[Signal] Your last turn failed")


async def test_one_failed_turn_is_only_tried_again(world) -> None:
    def fails_once(prompt: str, session_id: str) -> list:
        if prompt.startswith("[Signal] Your last turn failed"):
            return fake_reply("carried on", session_id)
        return fails(prompt, session_id)

    parent, builder = await local_builder(world, fails_once)
    [report] = await world.reports(parent, 1)

    assert "carried on" in report
    assert world.session(builder).record.work.moved_from is None


async def test_a_full_context_after_compaction_moves(world) -> None:
    parent, builder = await local_builder(world, fills_up)
    await world.reports(parent, 1)

    assert "its context was full" in moved(world, builder).model_why


async def test_a_full_context_before_any_compaction_doesnt(world) -> None:
    def full(prompt: str, session_id: str) -> list:
        return [ContextUsage(32000, 32768), AssistantText("still going")]

    _, builder = await local_builder(world, full)
    await world.daemon.until(lambda: world.session(builder).record.last_texts)

    assert world.session(builder).record.work.moved_from is None


async def test_the_manager_moves_work_that_isnt_good_enough(world) -> None:
    parent, builder = await local_builder(world, fake_reply)
    await world.reports(parent, 1)
    await settle(world, builder)

    status = await world.daemon.call(
        "move_off_local", id=builder, reason="it left the tests out.", sender=parent
    )

    assert status["id"] == builder
    assert moved(world, builder).model_why == "Moved from warm, local: it left the tests out."
    reports = await world.reports(parent, 2)
    assert "do building" in reports[1]


async def test_only_its_manager_moves_it(world) -> None:
    parent, builder = await local_builder(world, fake_reply)
    await world.reports(parent, 1)
    other = await world.manager()

    with pytest.raises(DaemonRequestError, match="you started"):
        await world.daemon.call("move_off_local", id=builder, reason="no", sender=other)
    assert world.session(builder).record.work.moved_from is None


async def test_a_failed_review_moves_nothing(world) -> None:
    parent, builder = await local_builder(world, fake_reply)
    world.claude.reply = lambda prompt, session_id: fake_reply("REVIEW FAILED", session_id)

    await world.helper(parent, "reviewing")
    await world.reports(parent, 2)

    assert world.session(builder).record.work.moved_from is None
    assert world.session(builder).record.model == "local/warm"


async def test_a_private_job_is_refused_before_anything_else(world, monkeypatch) -> None:
    parent = await world.manager()  # On Claude: every other rule would refuse it too.
    world.session(parent).record.private = PrivateJob()

    async def never(*args):
        raise AssertionError("picked a model for a private job")

    monkeypatch.setattr(fallback_move, "_replacement", never)

    with pytest.raises(SessionError, match="private job never moves"):
        await fall_back(world.daemon.manager, parent, "it stopped")


async def test_with_no_other_source_the_failure_says_so(world, settings) -> None:
    parent = await world.manager()
    settings(sources={"claude": False, "local": True})
    world.local.reply = fails

    builder = (await world.helper(parent, model="local/warm"))["id"]
    [report] = await world.reports(parent, 1)

    assert report.startswith(f"[Signal helper {builder}] failed:")
    assert "Signal couldn't move it off the local model" in report
    record = world.session(builder).record
    assert record.model == "local/warm" and record.work.moved_from is None


async def test_a_local_manager_moves_in_place(world) -> None:
    world.local.reply = dies
    made = await world.daemon.call(
        "create_manager", repo=str(world.repo), prompt="the whole job", model="local/warm"
    )

    await world.daemon.until(lambda: world.heard(made["id"]))
    await world.daemon.wait_for_state(made["id"], "idle")

    assert moved(world, made["id"]).role.value == "manager"
    assert "the whole job" in world.heard(made["id"])[0]


async def test_a_claude_agents_failed_turn_is_left_alone(world) -> None:
    parent = await world.manager()
    world.claude.reply = fails
    builder = (await world.helper(parent, model="sonnet"))["id"]
    [report] = await world.reports(parent, 1)

    assert report.startswith(f"[Signal helper {builder}] failed:")
    [process] = [s for s in world.claude.sessions if s.session_id != _id(world, parent)]
    assert len(process.prompts) == 1


def _id(world, agent_id: str) -> str:
    return world.session(agent_id).record.claude_session_id


async def test_a_replacement_reads_later_and_queued_messages(world) -> None:
    def busy(prompt: str, session_id: str) -> list:
        return []

    parent, builder = await local_builder(world, busy)
    await world.daemon.call("send", id=builder, prompt="use tabs, not spaces")
    await world.daemon.call("send", id=builder, prompt="and add a test")  # Both queued.

    await fall_back(world.daemon.manager, builder, "too slow")

    await world.daemon.until(lambda: world.heard(builder))
    prompt = world.heard(builder)[0]
    later = prompt.split("Later messages, newest last; these win:")[1]
    assert later.index("1. use tabs, not spaces") < later.index("2. and add a test")


async def test_signals_own_prompts_arent_later_messages(world) -> None:
    parent, builder = await local_builder(world, fails)
    await world.reports(parent, 1)

    assert world.session(builder).record.work.later == []


async def test_later_messages_drop_the_oldest_and_say_so(world) -> None:
    _, builder = await local_builder(world, lambda prompt, session_id: [])
    for number in range(MAX_LATER_MESSAGES + 2):
        await world.daemon.call("send", id=builder, prompt=f"note {number}")

    prompt = await replacement_prompt(world.session(builder).record)

    assert "(Older ones were dropped.)\n1. note 2\n" in prompt and "note 1\n" not in prompt


async def test_a_private_agents_messages_are_never_recorded(world) -> None:
    _, builder = await local_builder(world, lambda prompt, session_id: [])
    world.session(builder).record.private = PrivateJob()

    await world.daemon.call("send", id=builder, prompt="secret")

    assert world.session(builder).record.work.later == []


async def test_nothing_more_is_recorded_with_only_claude_on(world, settings) -> None:
    parent = await world.manager()
    settings(sources={"claude": True, "local": False})

    await world.daemon.call("send", id=parent, prompt="hello")

    work = world.session(parent).record.work
    assert work.later == [] and "later" not in work.to_json()


@pytest.mark.parametrize("when", ["waiting for the lock", "while the old process stops"])
async def test_the_owners_stop_wins_over_a_move(world, monkeypatch, when: str) -> None:
    _, builder = await local_builder(world, lambda prompt, session_id: [])
    session = world.session(builder)
    await world.daemon.until(lambda: session.agent is not None)
    manager = world.daemon.manager

    if when == "waiting for the lock":
        async with manager.helper_lock:
            move = asyncio.create_task(fall_back(manager, builder, "slow"))
            await asyncio.sleep(0)
            await manager.stop(builder)
    else:
        process, stopping = session.agent, asyncio.Event()

        async def slow_close() -> None:
            stopping.set()
            await asyncio.sleep(0.05)

        monkeypatch.setattr(process, "close", slow_close)
        move = asyncio.create_task(fall_back(manager, builder, "slow"))
        await stopping.wait()
        await manager.stop(builder)

    with pytest.raises(SessionError, match="stopped"):
        await move
    assert world.claude.sessions[1:] == []  # Only the manager's own.
    assert session.record.model == "local/warm" and session.record.work.moved_from is None


async def test_a_crash_between_stop_and_launch_leaves_no_move_behind(world) -> None:
    world.local.reply = lambda prompt, session_id: []
    made = await world.daemon.call(
        "create_manager", repo=str(world.repo), prompt="job", model="local/warm"
    )
    session = world.session(made["id"])
    session.record.work.is_waiting = True  # What start_again had saved when the daemon died.
    world.daemon.manager.save()

    world.service.cancel()
    await world.start()

    work = world.session(made["id"]).record.work
    assert not work.is_waiting and work.moved_from is None


async def test_nothing_is_marked_moved_until_the_old_process_stopped(world, monkeypatch) -> None:
    _, builder = await local_builder(world, lambda prompt, session_id: [])
    session = world.session(builder)

    async def hangs(keeps_first: bool) -> None:
        assert session.record.work.moved_from is None and session.record.work.is_waiting
        raise RuntimeError("the daemon died here")

    with monkeypatch.context() as patch:
        patch.setattr(session, "stop", hangs)
        with pytest.raises(RuntimeError):
            await fall_back(world.daemon.manager, builder, "slow")

    assert session.record.work.moved_from is None


@pytest.mark.parametrize("cleared_by", ["a good turn", "ten minutes"])
async def test_a_refused_move_is_tried_again(world, settings, monkeypatch, cleared_by) -> None:
    def scripted(prompt: str, session_id: str) -> list:
        good = prompt == "fine"
        return fake_reply(prompt, session_id) if good else fails(prompt, session_id)

    world.local.reply = scripted
    settings(sources={"claude": False, "local": True})
    refusals: list[str] = []
    original = fallback_move._replacement

    async def counted(manager, record):
        refusals.append(record.id)
        return await original(manager, record)

    monkeypatch.setattr(fallback_move, "_replacement", counted)
    made = await world.daemon.call(
        "create_manager", repo=str(world.repo), prompt="job", model="local/warm"
    )
    await world.daemon.until(lambda: len(refusals) == 1)

    if cleared_by == "a good turn":
        await world.daemon.call("send", id=made["id"], prompt="fine")
        await world.daemon.wait_for_state(made["id"], "idle")
    else:
        monkeypatch.setattr(trouble, "REFUSED_FOR_S", 0)
    await world.daemon.call("send", id=made["id"], prompt="again")

    await world.daemon.until(lambda: len(refusals) == 2)
