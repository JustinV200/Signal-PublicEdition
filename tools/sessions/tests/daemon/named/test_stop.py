"""A Stop pressed while a named manager is being started wins: nothing starts, and the message
is refused in words."""

import asyncio

import pytest
from support.named import NAME

from claude_sessions.ipc import DaemonRequestError

pytestmark = pytest.mark.asyncio


async def press(rig, op: str) -> None:
    await rig.daemon.call(op, **({"name": NAME} if op == "stop_named" else {"id": rig.agent}))


@pytest.mark.parametrize("op", ["stop", "stop_named", "interrupt"])
async def test_a_stop_while_it_wakes_wins(rig, monkeypatch, op: str) -> None:
    await rig.open()
    is_checking, may_go = asyncio.Event(), asyncio.Event()

    async def slow_check(record) -> None:
        is_checking.set()
        await may_go.wait()

    with monkeypatch.context() as patched:
        patched.setattr(rig.daemon.manager, "refuse_if_open_elsewhere", slow_check)
        # The second waits for the first one's turn.
        sending = [asyncio.create_task(rig.send(text)) for text in ("one", "two")]
        await is_checking.wait()
        await asyncio.sleep(0.05)
        await press(rig, op)
        may_go.set()
        refused = await asyncio.gather(*sending, return_exceptions=True)
    assert all("Send it again" in str(error) for error in refused)
    assert rig.processes == [] and rig.record.state.value == "stopped"

    await rig.talk("three")  # Sent after the Stop, so it starts.
    assert rig.prompts == ["three"]


@pytest.mark.parametrize("op", ["stop", "stop_named"])
async def test_a_stop_during_a_reload_wins(rig, op: str) -> None:
    await rig.open()
    await rig.talk("one")
    rig.set_up(instructions="New words.")
    gate = rig.processes[0].close_gate = asyncio.Event()
    sending = asyncio.create_task(rig.send("two"))
    await rig.daemon.until(lambda: rig.session.agent is None)
    pressing = asyncio.create_task(press(rig, op))
    await asyncio.sleep(0.05)
    gate.set()
    await pressing
    with pytest.raises(DaemonRequestError, match="^It was stopped .* Send it again"):
        await sending
    assert len(rig.processes) == 1
    assert rig.record.state.value == "stopped"


async def test_a_stop_while_a_restart_waits_its_turn_wins(rig) -> None:
    await rig.open()
    await rig.talk("one")
    await rig.daemon.call("stop", id=rig.agent)
    async with rig.session.turn_lock:
        restarting = asyncio.create_task(rig.daemon.call("restart", id=rig.agent))
        await asyncio.sleep(0.05)
        await rig.daemon.call("stop", id=rig.agent)
    with pytest.raises(DaemonRequestError, match="^It was stopped"):
        await restarting
    assert len(rig.processes) == 1 and rig.record.state.value == "stopped"
