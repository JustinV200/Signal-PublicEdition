"""What the old chat started never reaches a new one, which may run on another source."""

import asyncio

import pytest
from support.named import OWNER
from support.switching import TARGET, silent

from claude_sessions.agents.local import LocalModel
from claude_sessions.daemon.helpers import report
from claude_sessions.daemon.helpers import start as helper_start
from claude_sessions.daemon.lifecycle import reload, switch_checks
from claude_sessions.ipc import DaemonRequestError
from claude_sessions.ipc.ops.agent_pick import Choice

pytestmark = pytest.mark.asyncio

FIRED = "[Signal wait] Your wait {} fired (at 10:00).\nYou were waiting for: the old text"


async def start_helper(rig) -> dict:
    ask = {"sender": rig.agent, "job": "building", "prompt": "build", "model": "sonnet"}
    return await rig.daemon.call("start_helper", **ask)


async def with_finished_helper(rig):
    """A chat whose helper has a report that wasn't delivered yet; returns the helper."""
    await rig.open()
    await rig.talk("one")
    rig.claude.reply = silent
    made = await start_helper(rig)
    helper = rig.daemon.manager.session(made["id"])
    helper.record.work.outcome = f"[Signal helper {made['id']}] finished:\nthe old text"
    return helper


def gate_the_model_check(monkeypatch) -> tuple[asyncio.Event, asyncio.Event]:
    """Hold a new chat at its last check, its lock taken: (it got there, let it go on)."""
    is_there, may_go = asyncio.Event(), asyncio.Event()

    async def slowly(url: str) -> tuple[LocalModel, ...]:
        is_there.set()
        await may_go.wait()
        return (LocalModel("warm", 32_768, True, None, None, True),)

    monkeypatch.setattr(switch_checks, "list_local", slowly)
    return is_there, may_go


async def test_a_new_chat_ends_the_old_ones_helpers_waits_and_reloads(rig, monkeypatch) -> None:
    helper = await with_finished_helper(rig)
    scheduler = rig.daemon.scheduler
    ask = {"agent": rig.agent, "what": "the old text", "in_minutes": 60}
    old = (await rig.daemon.call("add_wait", **ask))["item_id"]
    reload._pending.add(rig.agent)

    await rig.switch(TARGET, new_chat=True)
    assert rig.daemon.manager.helpers_of(rig.agent) == [] and helper.agent is None
    assert rig.agent not in reload._pending
    await rig.daemon.until(lambda: scheduler.items == {})

    # The scheduler had begun on it already.
    with pytest.raises(DaemonRequestError, match="chat the owner has ended"):
        await rig.send(FIRED.format(old))
    assert rig.local.sessions == []

    # The new chat's own still work.
    await rig.talk("fresh")
    assert (await start_helper(rig))["parent"] == rig.agent
    new = (await rig.daemon.call("add_wait", **ask))["item_id"]
    await rig.talk(FIRED.format(new))
    assert rig.local.sessions[0].prompts == ["fresh", FIRED.format(new)]


async def test_a_report_that_waited_for_the_new_chat_is_not_delivered(rig, monkeypatch) -> None:
    helper = await with_finished_helper(rig)
    is_there, may_go = gate_the_model_check(monkeypatch)
    switching = asyncio.create_task(rig.switch(TARGET, new_chat=True))
    await is_there.wait()
    manager = rig.daemon.manager
    late = [
        asyncio.create_task(report.deliver(manager, helper)),
        asyncio.create_task(manager.send(rig.agent, "[Signal] Your wait w-1 ended: the old text")),
    ]
    # The owner's own message, sent at that moment, starts the new chat.
    owners = asyncio.create_task(rig.send(f"{OWNER}[Signal wait] what is this?"))
    await asyncio.sleep(0.05)
    may_go.set()
    await switching
    results = await asyncio.gather(*late, return_exceptions=True)
    assert results[0] is None and "has ended" in str(results[1])
    await owners
    assert rig.processes[0].prompts == ["one"]
    assert [one.prompts for one in rig.local.sessions] == [[f"{OWNER}[Signal wait] what is this?"]]


async def test_a_stop_while_a_report_waits_keeps_it_stopped(rig) -> None:
    helper = await with_finished_helper(rig)
    async with rig.session.turn_lock:
        delivering = asyncio.create_task(report.deliver(rig.daemon.manager, helper))
        await asyncio.sleep(0.05)
        await rig.daemon.call("stop", id=rig.agent)
    await delivering
    assert rig.session.agent is None and rig.processes[0].prompts == ["one"]
    assert helper.record.work.is_open and helper.record.work.outcome  # Told when it runs again.


async def test_a_helper_still_being_picked_for_the_old_chat_never_starts(rig, monkeypatch) -> None:
    await rig.open()
    await rig.talk("one")
    is_picking, may_go = asyncio.Event(), asyncio.Event()

    async def slow_pick(*args, **kwargs) -> Choice:
        is_picking.set()
        await may_go.wait()
        return Choice("sonnet", "why")

    monkeypatch.setattr(helper_start, "choose_helper_model", slow_pick)
    starting = asyncio.create_task(start_helper(rig))
    await is_picking.wait()
    await rig.switch(TARGET, new_chat=True)
    await rig.talk("fresh")
    may_go.set()
    with pytest.raises(DaemonRequestError, match="has ended"):
        await starting
    assert rig.daemon.manager.helpers_of(rig.agent) == []
