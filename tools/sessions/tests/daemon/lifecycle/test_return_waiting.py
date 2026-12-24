"""A manager waiting for its first turn over daemon restarts: never lost, never told twice."""

import json
from pathlib import Path

import pytest
from support.fleet import Fleet

from claude_sessions.daemon import SessionError
from claude_sessions.daemon.fallback.start_again import start_again
from claude_sessions.ipc import DaemonRequestError

pytestmark = pytest.mark.asyncio


@pytest.fixture
def fleet(fake_adapter_daemon, repo: Path) -> Fleet:
    return Fleet(fake_adapter_daemon, repo)


async def _clean_restart(daemon) -> None:
    await daemon.close()
    await daemon.start()


def _saved(fleet: Fleet) -> dict:
    saved = json.loads(fleet.daemon.records_file.read_text(encoding="utf-8"))
    return saved.get("first_prompts", {})


@pytest.mark.parametrize("is_crash", [True, False])
async def test_a_waiting_manager_goes_back_in_line_and_is_told_once(
    fleet: Fleet, is_crash: bool
) -> None:
    await fleet.view(on=True, agents=1)
    first = await fleet.start("one")
    second, third = await fleet.start("two"), await fleet.start("three")
    # On disk by the time the call is answered.
    assert _saved(fleet)[third] == {"prompts": ["three"], "is_sending": False}
    await fleet.daemon.call("send", id=second, prompt="two b")
    await fleet.waiting(2)

    await (fleet.daemon.crash_and_restart() if is_crash else _clean_restart(fleet.daemon))

    # The one that worked is stopped, as after any restart; the oldest waiting one starts.
    assert (await fleet.daemon.call("status", id=first))["state"] == "stopped"
    await fleet.working_on(second, "two")
    await fleet.waiting(1)
    fleet.end_turn(second)
    await fleet.working_on(third, "three")
    fleet.end_turn(third)
    await fleet.working_on(second, "two", "two b")
    assert _saved(fleet) == {}

    await fleet.daemon.crash_and_restart()
    assert fleet.delivered(second) == ["two", "two b"]
    assert (await fleet.daemon.call("status", id=third))["state"] == "stopped"


@pytest.mark.parametrize("how", ["crash", "shutdown", "send fails", "dies unanswered"])
async def test_a_first_prompt_that_may_have_gone_out_is_shown_and_only_the_owner_sends_again(
    fleet: Fleet, how: str
) -> None:
    def set_up(agent) -> None:
        if how in ("crash", "shutdown"):
            agent.may_send.clear()

    await fleet.view(on=True, agents=1)
    first = await fleet.start("one")
    fleet.daemon.adapter.on_open = set_up
    second = await fleet.start("the whole job")
    await fleet.waiting(1)
    if how == "send fails":
        fleet.agent(second).send_error = OSError("the pipe broke")
    fleet.end_turn(first)
    await fleet.daemon.until(lambda: _saved(fleet)[second]["is_sending"])
    fleet.daemon.adapter.on_open = lambda agent: None
    if how == "crash":
        await fleet.daemon.crash_and_restart()
    elif how == "shutdown":
        await _clean_restart(fleet.daemon)
    else:
        fleet.agent(second).die()
        await fleet.daemon.until(lambda: not fleet.daemon.manager.session(second).is_live)
    opened = len(fleet.daemon.adapter.sessions)

    status = await fleet.daemon.call("status", id=second)
    assert (status["state"], status["is_live"]) == ("error", False)
    assert status["error"].endswith("the whole job")
    # The console matches this phrase (web/src/agents/stateWords.ts).
    assert "It may already have got its first message" in status["error"]
    for prompt in (None, "[Signal wait] it fired", "[Signal schedule] it fired"):
        with pytest.raises(DaemonRequestError, match="the whole job"):
            if prompt is None:
                await fleet.daemon.call("restart", id=second)
            else:
                await fleet.daemon.call("send", id=second, prompt=prompt)
    assert len(fleet.daemon.adapter.sessions) == opened
    assert _saved(fleet)[second]["prompts"] == ["the whole job"]

    # The owner's own message, as the console sends it, is what is sent, in a new conversation.
    again = "[Signal console, phone] Alex: do it again"
    sent = await fleet.daemon.call("send", id=second, prompt=again)
    assert sent["queued"] and sent["turn_id"]
    await fleet.working_on(second, again)
    assert fleet.agent(second).spec.resume is None
    fleet.end_turn(second)
    await fleet.daemon.wait_for_state(second, "idle")
    assert _saved(fleet) == {}


async def test_one_stopped_or_removed_by_the_owner_doesnt_come_back(fleet: Fleet) -> None:
    await fleet.view(on=True, agents=1)
    await fleet.start("one")
    stopped, removed = await fleet.start("two"), await fleet.start("three")
    await fleet.waiting(2)
    await fleet.daemon.call("stop", id=stopped)
    await fleet.daemon.call("remove_agent", id=removed)
    assert _saved(fleet) == {}
    await fleet.daemon.crash_and_restart()
    assert (await fleet.daemon.call("status", id=stopped))["state"] == "stopped"
    assert fleet.delivered(stopped) == fleet.delivered(removed) == []


def _cant_open(agent) -> None:
    raise RuntimeError("no such program")


def _cant_start(agent) -> None:
    agent.start_error = RuntimeError("no such program")


@pytest.mark.parametrize("fails", [_cant_open, _cant_start])
async def test_jobs_whose_start_fails_are_kept_until_one_works(fleet: Fleet, fails) -> None:
    await fleet.view(on=True, agents=1)
    await fleet.start("one")
    second, third = await fleet.start("two"), await fleet.start("three")
    await fleet.waiting(2)
    fleet.daemon.adapter.on_open = fails
    for _ in range(2):
        await _clean_restart(fleet.daemon)
        for agent_id in (second, third):
            status = await fleet.daemon.wait_for_state(agent_id, "error")
            assert "no such program" in status["error"] and "saved" in status["error"]
    assert {i: entry["prompts"] for i, entry in _saved(fleet).items()} == {
        second: ["two"],
        third: ["three"],
    }

    # Restart sends exactly the job; a message goes after it.
    fleet.daemon.adapter.on_open = lambda agent: None
    await fleet.daemon.call("restart", id=second)
    sent = await fleet.daemon.call("send", id=third, prompt="three b")
    assert sent["turn_id"] == fleet.daemon.manager.session(third).last_queued_id
    await fleet.working_on(second, "two")
    fleet.end_turn(second)
    await fleet.working_on(third, "three")
    fleet.end_turn(third)
    await fleet.working_on(third, "three", "three b")
    assert fleet.agent(second).spec.resume is fleet.agent(third).spec.resume is None
    assert _saved(fleet) == {}


@pytest.mark.parametrize("back", ["restart button", "daemon restart", "resume", "move"])
async def test_a_program_that_ends_while_waiting_loses_nothing(fleet: Fleet, back: str) -> None:
    await fleet.view(on=True, agents=1)
    first, second = await fleet.start("one"), await fleet.start("two")
    await fleet.daemon.call("send", id=second, prompt="two b")
    await fleet.waiting(1)
    turn_id = fleet.daemon.manager.session(second).next_turn_id
    with pytest.raises(SessionError, match="hasn't begun"):  # Nothing to compact or clear.
        fleet.daemon.manager.session(second).require_control()
    fleet.agent(second).die()
    await fleet.daemon.until(lambda: not fleet.daemon.manager.session(second).is_live)
    assert await fleet.view() == (True, 1, 1, 0)
    assert "saved" in (await fleet.daemon.call("status", id=second))["error"]

    if back == "restart button":
        await fleet.daemon.call("restart", id=second)
        assert fleet.daemon.manager.session(second).next_turn_id == turn_id
    elif back == "daemon restart":
        await fleet.daemon.crash_and_restart()
    elif back == "resume":
        conversation = fleet.daemon.manager.session(second).record.claude_session_id
        await fleet.daemon.call("resume", session=conversation, prompt="two c")
    else:
        manager = fleet.daemon.manager
        await start_again(manager, manager.session(second), "sonnet", "why", "started before")
    if back != "daemon restart":
        fleet.end_turn(first)
    told = ["two", "two b"] + (["two c"] if back == "resume" else [])
    for count in range(1, len(told) + 1):
        await fleet.working_on(second, *told[:count])
        fleet.end_turn(second)
    assert fleet.agent(second).spec.resume is None


async def test_odd_saved_prompts_cost_no_agent_and_are_never_sent_on_a_guess(
    fleet: Fleet,
) -> None:
    ids = [await fleet.start("one") for _ in range(3)]
    await fleet.daemon.close()
    data = json.loads(fleet.daemon.records_file.read_text(encoding="utf-8"))
    odd = ("text", {"prompts": ["two", 3], "is_sending": False}, {"prompts": ["two"]})
    data["first_prompts"] = dict(zip(ids, odd, strict=True)) | {"s-gone": {"prompts": ["x"]}}
    fleet.daemon.records_file.write_text(json.dumps(data), encoding="utf-8")
    await fleet.daemon.start()
    states = [(await fleet.daemon.call("status", id=i))["state"] for i in ids]
    # No word on whether it was being sent counts as "maybe".
    assert states == ["stopped", "stopped", "error"]
    assert [fleet.delivered(agent_id) for agent_id in ids] == [["one"]] * 3
