"""A named manager's waits while the scheduler's CLI is slow or fails."""

import asyncio
from dataclasses import replace

import pytest
from support.switching import TARGET

from claude_sessions.ipc import DaemonRequestError

pytestmark = pytest.mark.asyncio

FIRED = "[Signal wait] Your wait {} fired (CI ended).\nYou were waiting for: CI"


def hold_answer(rig, monkeypatch, command: str) -> tuple[asyncio.Event, asyncio.Event]:
    """The scheduler does `command`, but its CLI answers only later: (it did, let it answer)."""
    is_done, may_answer = asyncio.Event(), asyncio.Event()

    async def slow_cli(argv, stdin, token):
        answer = await rig.daemon.scheduler(argv, stdin, token)
        if argv[0] == command:
            is_done.set()
            await may_answer.wait()
        return answer

    waits = rig.daemon.manager.waits
    link = replace(waits._link, run_cli=slow_cli)
    monkeypatch.setattr(waits, "_link", link)
    monkeypatch.setattr(waits._deleter, "_link", link)
    return is_done, may_answer


def add_wait(rig) -> asyncio.Task:
    trigger = {"kind": "event", "source": "gh", "pr": 12}
    return asyncio.create_task(
        rig.daemon.call("add_wait", agent=rig.agent, what="CI", trigger=trigger)
    )


@pytest.mark.parametrize("command", ["add", "show"])
async def test_a_wait_that_fires_while_it_is_made_arrives(rig, monkeypatch, command: str) -> None:
    await rig.open()
    await rig.talk("one")
    is_done, may_answer = hold_answer(rig, monkeypatch, command)
    adding = add_wait(rig)
    await is_done.wait()
    [item_id] = rig.daemon.scheduler.items
    sending = asyncio.create_task(rig.send(FIRED.format(item_id)))
    if command == "add":  # Its id isn't known before the CLI answers.
        await asyncio.sleep(0.05)
        may_answer.set()
    await sending
    may_answer.set()
    await adding
    await rig.daemon.wait_for_state(rig.agent, "idle")
    assert rig.prompts == ["one", FIRED.format(item_id)]


@pytest.mark.parametrize("command", ["add", "show"])
async def test_a_wait_still_being_made_ends_with_its_chat(rig, monkeypatch, command: str) -> None:
    await rig.open()
    await rig.talk("one")
    is_done, may_answer = hold_answer(rig, monkeypatch, command)
    adding = add_wait(rig)
    await is_done.wait()
    [item_id] = rig.daemon.scheduler.items
    late = asyncio.create_task(rig.send(FIRED.format(item_id)))
    await asyncio.sleep(0.05)
    await rig.daemon.wait_for_state(rig.agent, "idle")
    told = len(rig.prompts)  # With its id known, it was the old chat's own.
    await rig.switch(TARGET, new_chat=True)
    may_answer.set()
    with pytest.raises(DaemonRequestError, match="its chat ended"):
        await adding
    await asyncio.gather(late, return_exceptions=True)
    assert len(rig.prompts) == told and rig.local.sessions == []
    await rig.daemon.until(lambda: rig.daemon.scheduler.items == {})
    assert rig.daemon.manager.waits.views() == []


@pytest.mark.parametrize("ending", ["fails", "shutdown"])
async def test_a_new_chat_never_waits_for_the_scheduler(rig, monkeypatch, ending: str) -> None:
    await rig.open()
    await rig.talk("one")
    made = [await add_wait(rig) for _ in range(3)]
    is_stuck, scheduler = asyncio.Event(), rig.daemon.scheduler

    async def bad_cli(argv, stdin, token):
        if argv[0] == "delete" and (ending == "shutdown" or argv[1] == made[0]["item_id"]):
            is_stuck.set()
            if ending == "shutdown":
                await asyncio.Event().wait()
            return {"ok": False, "error": "busy"}
        return await scheduler(argv, stdin, token)

    waits = rig.daemon.manager.waits
    link = replace(waits._link, run_cli=bad_cli)
    monkeypatch.setattr(waits._deleter, "_link", link)
    await asyncio.wait_for(rig.switch(TARGET, new_chat=True), 5)
    assert waits.views() == []
    with pytest.raises(DaemonRequestError, match="chat the owner has ended"):
        await rig.send(FIRED.format(made[0]["item_id"]))
    await is_stuck.wait()
    if ending == "fails":  # The others went all the same.
        await rig.daemon.until(lambda: list(scheduler.items) == [made[0]["item_id"]])
    else:
        await asyncio.wait_for(rig.daemon.manager.stop_all(), 5)
        assert len(scheduler.items) == 3

    # What is left is deleted later, also by the next daemon.
    await rig.daemon.crash_and_restart()
    await rig.daemon.manager.waits.refresh(rig.daemon.manager.send)
    await rig.daemon.until(lambda: rig.daemon.manager.waits._deleter.waits == [])
    assert scheduler.items == {}
