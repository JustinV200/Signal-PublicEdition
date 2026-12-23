"""Helpers: a manager's builders and reviewers, how they report, and who may start them."""

import asyncio

import pytest
from support.fakes import fake_reply

from claude_sessions.agents import TurnEnded
from claude_sessions.daemon.helpers import MAX_HELPERS
from claude_sessions.daemon.helpers import start as helper_start
from claude_sessions.ipc import DaemonRequestError
from claude_sessions.roles import limits_for, role_prompt

pytestmark = pytest.mark.asyncio


def silent(prompt: str, session_id: str) -> list:
    """A turn that never ends."""
    return []


async def test_builder_result_reaches_parent(world) -> None:
    parent = await world.manager("local/warm")

    builder = await world.helper(parent, model="local/warm")
    reviewer = await world.helper(parent, "reviewing")
    reports = await world.reports(parent, 2)

    assert (builder["role"], builder["parent"]) == ("helper", parent)
    assert builder["worktree"] is None and builder["repo_path"] == str(world.repo.resolve())
    for made in (builder, reviewer):
        [report] = [r for r in reports if r.startswith(f"[Signal helper {made['id']}] finished:")]
        assert "do " in report
    # The builder has no tier, so the Balanced pick for a review qualifies.
    assert reviewer["model"] == "opus"
    for made in (builder, reviewer):
        await world.daemon.wait_for_state(made["id"], "stopped")
    # Told once each, and the helpers sit under their manager in the tree.
    assert len(await world.reports(parent, 2)) == 2
    tree = await world.daemon.call("tree")
    assert [n["id"] for n in tree["managers"]] == [parent, builder["id"], reviewer["id"]]


async def test_a_reviewer_may_not_edit(world) -> None:
    parent = await world.manager()
    world.claude.reply = silent

    await world.helper(parent, model="sonnet")
    await world.helper(parent, "reviewing")

    builder, reviewer = (s.spec.role for s in world.claude.sessions[-2:])
    assert (builder, reviewer) == ("helper", "helper_reviewer")
    for role in (builder, reviewer):
        limits = limits_for(role)
        for tool in ("mcp__sessions__start_helper", "Agent", "mcp__scheduler__schedule_add"):
            assert not limits.is_allowed(tool), (role, tool)
        assert limits.is_allowed("Bash")
    assert limits_for(builder).is_allowed("Edit")
    assert not limits_for(reviewer).is_allowed("Edit")
    assert not limits_for(reviewer).is_allowed("Write")


async def test_only_a_manager_starts_helpers(world) -> None:
    parent = await world.manager()
    world.claude.reply = silent
    helper = await world.helper(parent, model="sonnet")
    main = await world.daemon.call("ensure_main", repo=str(world.repo), prompt="hi")

    for caller in (helper["id"], main["id"], "outside", "s-00000000"):
        with pytest.raises(DaemonRequestError, match="Only a manager"):
            await world.helper(caller)


async def test_seventh_helper_refused(world) -> None:
    parent = await world.manager()
    world.claude.reply = silent
    for _ in range(MAX_HELPERS):
        await world.helper(parent, model="sonnet")

    with pytest.raises(DaemonRequestError, match="already running"):
        await world.helper(parent, model="sonnet")


async def test_removed_manager_takes_helpers(world) -> None:
    parent = await world.manager()
    world.claude.reply = silent
    helper = await world.helper(parent, model="sonnet")
    process = world.claude.sessions[-1]

    await world.daemon.call("remove_agent", id=parent)

    assert process.is_closed
    assert helper["id"] not in world.daemon.manager.by_id()


async def test_crashed_helper_is_reported(world) -> None:
    parent = await world.manager()
    world.claude.reply = silent
    helper = await world.helper(parent, model="sonnet")
    [process] = [s for s in world.claude.sessions if s.prompts and "do building" in s.prompts[0]]

    process.die()

    [report] = await world.reports(parent, 1)
    assert report.startswith(f"[Signal helper {helper['id']}] failed:")
    assert "exited unexpectedly" in report


async def test_a_report_waits_for_its_manager_and_survives_a_restart(world) -> None:
    parent = await world.manager()
    world.claude.reply = silent
    helper = await world.helper(parent, model="sonnet")

    world.service.cancel()
    await world.daemon.manager.stop_all()
    await world.start()  # The helper never finished; the manager isn't running.
    assert world.session(helper["id"]).record.work.outcome

    world.claude.reply = fake_reply
    await world.daemon.call("resume", session=parent, prompt="carry on")

    [report] = await world.reports(parent, 1)
    assert "restarted before it finished" in report


@pytest.mark.parametrize("wait_s", [30.0, 0.05])
async def test_a_busy_local_model_is_waited_for(world, settings, monkeypatch, wait_s) -> None:
    settings(trials={"building": {"model": "local/warm", "passed_on": "2027-01-01"}})
    monkeypatch.setattr(helper_start, "BUSY_WAIT_S", wait_s)
    monkeypatch.setattr(helper_start, "BUSY_POLL_S", 0.01)
    parent = await world.manager("local/warm")
    [turn] = world.local.sessions
    turn.reply = silent
    await world.daemon.call("send", id=parent, prompt="keep going")

    helper = await world.helper(parent)

    assert helper["waiting"] is True and helper["model"] == "local/warm"
    if wait_s > 1:
        turn._events.put_nowait(TurnEnded(turn.session_id, "", False, None, None))
        await world.daemon.until(lambda: len(world.local.sessions) > 1)
        assert world.session(helper["id"]).record.model == "local/warm"
    else:
        await world.daemon.until(lambda: any(s.prompts for s in world.claude.sessions))
        record = world.session(helper["id"]).record
        assert record.model != "local/warm" and "busy" in record.model_why


@pytest.mark.parametrize("local_on", [False, True])
async def test_only_claude_leaves_the_prompt_as_it_was(world, settings, local_on) -> None:
    if not local_on:
        settings(sources={"claude": True})

    prompt = role_prompt("manager", "s-1")

    assert ("start_helper" in prompt) is local_on
    assert prompt.endswith("refuses it.\n") is not local_on
    assert "{helpers}" not in prompt


async def busy_parent_with_a_finished_helper(world) -> tuple[str, str]:
    """A manager in a turn that never ends, and its helper that has its report ready."""
    parent = await world.manager()
    turn = world.claude.sessions[-1]
    turn.reply = silent
    await world.daemon.call("send", id=parent, prompt="long job")
    helper = (await world.helper(parent, model="sonnet"))["id"]
    await world.daemon.wait_for_state(helper, "stopped")
    await asyncio.sleep(0.05)  # Past the service's try at telling the parent.
    return parent, helper


async def test_a_busy_parents_report_survives_a_daemon_restart(world) -> None:
    parent, helper = await busy_parent_with_a_finished_helper(world)

    world.service.cancel()
    await world.daemon.manager.stop_all()
    await world.start()
    await world.daemon.call("resume", session=parent, prompt="carry on")

    await world.reports(parent, 1)
    await world.daemon.wait_for_state(parent, "idle")
    assert len(await world.reports(parent, 1)) == 1
    assert not world.session(helper).record.work.is_open


async def test_a_busy_parents_report_survives_a_stop(world) -> None:
    parent, helper = await busy_parent_with_a_finished_helper(world)

    await world.daemon.call("stop", id=parent)
    await world.daemon.call("resume", session=parent, prompt="carry on")

    await world.reports(parent, 1)
    await world.daemon.wait_for_state(parent, "idle")
    assert len(await world.reports(parent, 1)) == 1


async def test_a_long_brief_isnt_cut(world) -> None:
    parent = await world.manager("local/warm")
    brief = "x" * 60_000 + " THE END"

    made = await world.daemon.call(
        "start_helper", sender=parent, job="building", prompt=brief, model="sonnet"
    )

    await world.reports(parent, 1)
    assert world.heard(made["id"])[0].endswith("THE END")
    assert world.session(made["id"]).record.work.prompt.endswith("THE END")


async def test_an_interrupted_helper_says_so(world) -> None:
    parent = await world.manager()
    world.claude.reply = silent
    helper = (await world.helper(parent, model="sonnet"))["id"]
    await world.daemon.until(lambda: world.heard(helper))

    await world.daemon.call("interrupt", id=helper)

    [report] = await world.reports(parent, 1)
    assert report.startswith(f"[Signal helper {helper}] was interrupted before it finished.")


async def test_no_helper_for_a_manager_removed_while_its_model_is_picked(
    world, monkeypatch
) -> None:
    parent = await world.manager()
    picking, removed = asyncio.Event(), asyncio.Event()
    original = helper_start.choose_helper_model

    async def slow(*args):
        picking.set()
        await removed.wait()
        return await original(*args)

    monkeypatch.setattr(helper_start, "choose_helper_model", slow)
    asked = asyncio.create_task(world.helper(parent, model="sonnet"))
    await picking.wait()
    await world.daemon.call("remove_agent", id=parent)
    removed.set()

    with pytest.raises(DaemonRequestError, match="was removed"):
        await asked
    assert world.daemon.manager.by_id() == {}


async def test_the_parent_hears_that_an_open_helper_was_removed(world) -> None:
    parent = await world.manager()
    world.claude.reply = silent
    helper = (await world.helper(parent, model="sonnet"))["id"]

    await world.daemon.call("remove_agent", id=helper)

    [report] = await world.reports(parent, 1)
    assert report == f"[Signal helper {helper}] was removed before it reported."
