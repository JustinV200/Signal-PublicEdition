"""Throttled mode, through the real daemon: who waits, who doesn't, and when
those waiting start."""

import random
from pathlib import Path

import pytest
from support.fleet import Fleet

from claude_sessions.daemon.session import SessionState
from claude_sessions.daemon.throttled_mode import DEFAULT_AGENTS, MAX_AGENTS, ThrottledMode
from claude_sessions.ipc import DaemonRequestError
from claude_sessions.ipc.ops.sessions import throttled_mode as throttled_mode_op

pytestmark = pytest.mark.asyncio


@pytest.fixture
def fleet(fake_adapter_daemon, repo: Path) -> Fleet:
    return Fleet(fake_adapter_daemon, repo)


async def test_agents_over_the_number_wait_and_start_in_order(fleet: Fleet) -> None:
    events: list[dict] = []
    fleet.daemon.bus.add_observer(events.append)
    await fleet.view(on=True, agents=1)
    first = await fleet.start("one")
    second = await fleet.start("two")
    third = await fleet.start("three")
    await fleet.daemon.until(lambda: fleet.daemon.manager.throttled_mode.view()["waiting"] == 2)
    status = await fleet.daemon.call("status", id=second)
    assert (status["state"], status["waits_turn"], status["queued_count"]) == ("idle", True, 1)
    kinds = [event["agent"] for event in events if event["type"] == "throttled_mode"]
    assert kinds == ["", second, third], "pages are told of the change and of each wait"
    # More for a waiting agent queues behind its first prompt, and more for a working one
    # goes after the agents already in line.
    assert (await fleet.daemon.call("send", id=second, prompt="two b"))["queued"]
    assert (await fleet.daemon.call("send", id=first, prompt="one b"))["queued"]

    fleet.end_turn(first)
    await fleet.working_on(second, "two")
    fleet.end_turn(second)
    await fleet.working_on(third, "three")
    fleet.end_turn(third)
    await fleet.working_on(first, "one", "one b")
    fleet.end_turn(first)
    await fleet.working_on(second, "two", "two b")
    assert await fleet.view() == (True, 1, 1, 0)


async def test_turning_it_off_starts_who_waits_and_on_stops_nobody(
    fleet: Fleet,
) -> None:
    await fleet.view(on=True, agents=1)
    first, second = await fleet.start("one"), await fleet.start("two")
    await fleet.daemon.until(lambda: fleet.daemon.manager.throttled_mode.view()["waiting"] == 1)
    await fleet.view(on=False)
    await fleet.working_on(second, "two")
    assert await fleet.view(on=True) == (True, 1, 2, 0)
    assert fleet.agent(first).interrupts == fleet.agent(second).interrupts == 0
    # One place is still too many taken, so nothing new starts until both are done.
    third = await fleet.start("three")
    fleet.end_turn(first)
    await fleet.daemon.wait_for_state(first, "idle")
    assert fleet.agent(third).prompts == []
    fleet.end_turn(second)
    await fleet.working_on(third, "three")


async def test_main_never_waits_and_a_stopped_agent_leaves_the_line(fleet: Fleet) -> None:
    await fleet.view(on=True, agents=1)
    first, second = await fleet.start("one"), await fleet.start("two")
    third = await fleet.start("three")
    main = await fleet.daemon.call("ensure_main", repo=str(fleet.repo), prompt="hello")
    await fleet.working_on(main["id"], "hello")
    await fleet.daemon.until(lambda: fleet.daemon.manager.throttled_mode.view()["waiting"] == 2)
    await fleet.daemon.call("stop", id=second)
    assert await fleet.view() == (True, 1, 1, 1)
    # Stopping the one that works gives its place away too.
    await fleet.daemon.call("stop", id=first)
    await fleet.working_on(third, "three")


async def test_the_op_refuses_a_number_out_of_range(fleet: Fleet) -> None:
    assert throttled_mode_op.MAX_AGENTS == MAX_AGENTS
    for agents in (0, MAX_AGENTS + 1):
        with pytest.raises((DaemonRequestError, ValueError)):
            await fleet.view(agents=agents)
    assert await fleet.view() == (False, DEFAULT_AGENTS, 0, 0)


async def test_it_is_kept_and_an_odd_file_means_off(tmp_path: Path) -> None:
    path = tmp_path / ".state" / "throttled-mode.json"
    ThrottledMode(path).set(True, 3)
    ThrottledMode(path).set(agents=4)
    kept = ThrottledMode(path).view()
    assert (kept["on"], kept["agents"]) == (True, 4)
    for odd in ("", "[]", '{"on": 1, "agents": true}', '{"on": "true", "agents": 0}'):
        path.write_text(odd, encoding="utf-8")
        view = ThrottledMode(path).view()
        assert (view["on"], view["agents"]) == (False, DEFAULT_AGENTS)


@pytest.mark.parametrize("send_first", [True, False])
async def test_a_message_to_a_manager_still_starting_waits_until_it_is_connected(
    fleet: Fleet, send_first: bool
) -> None:
    """A place that frees up before the slow start is done isn't used on it too early."""
    await fleet.view(on=True, agents=1)
    first = await fleet.start("one")
    fleet.daemon.adapter.on_open = lambda agent: agent.may_start.clear()
    second = await fleet.start("two")
    if send_first:
        await fleet.daemon.call("send", id=second, prompt="two b")
    fleet.end_turn(first)
    await fleet.daemon.wait_for_state(first, "idle")
    if not send_first:
        await fleet.daemon.call("send", id=second, prompt="two b")
    status = await fleet.daemon.call("status", id=second)
    assert (status["state"], status["waits_turn"], status["error"]) == ("idle", True, None)
    fleet.agent(second).may_start.set()
    await fleet.working_on(second, "two")
    assert await fleet.view() == (True, 1, 1, 0)


async def test_a_failed_start_gives_no_place_away(fleet: Fleet) -> None:
    def fail(agent) -> None:
        agent.start_error = RuntimeError("no such program")

    await fleet.view(on=True, agents=1)
    first = await fleet.start("one")
    fleet.daemon.adapter.on_open = fail
    broken = await fleet.start("two")
    fleet.daemon.adapter.on_open = lambda agent: None
    status = await fleet.daemon.wait_for_state(broken, "error")
    assert "no such program" in status["error"]
    third = await fleet.start("three")
    await fleet.waiting(1)
    fleet.end_turn(first)
    await fleet.working_on(third, "three")
    assert await fleet.view() == (True, 1, 1, 0)


async def test_an_approval_gives_its_place_up_and_takes_it_back(fleet: Fleet) -> None:
    await fleet.view(on=True, agents=1)
    first, second = await fleet.start("one"), await fleet.start("two")
    await fleet.waiting(1)
    session = fleet.daemon.manager.session(first)
    session.set_state(SessionState.AWAITING_PERMISSION)
    await fleet.working_on(second, "two")
    session.set_state(SessionState.WORKING)
    assert await fleet.view() == (True, 1, 2, 0)
    # One more than the setting works for a moment, so both have to end before a third.
    third = await fleet.start("three")
    await fleet.waiting(1)
    fleet.end_turn(second)
    await fleet.daemon.wait_for_state(second, "idle")
    assert fleet.agent(third).prompts == []
    fleet.end_turn(first)
    await fleet.working_on(third, "three")


async def test_a_reload_says_its_prompt_is_queued(fleet: Fleet) -> None:
    manager = await fleet.start("one")
    fleet.end_turn(manager)
    await fleet.daemon.wait_for_state(manager, "idle")
    await fleet.view(on=True, agents=1)
    await fleet.start("two")
    await fleet.daemon.call("reload_tools", repo=str(fleet.repo))
    sent = await fleet.daemon.call("send", id=manager, prompt="one b")
    assert (sent["queued"], sent["waits_turn"]) == (True, True)
    assert sent["turn_id"] == fleet.daemon.manager.session(manager).next_turn_id is not None


@pytest.mark.parametrize("seed", range(20))
async def test_whatever_happens_no_place_is_lost_and_everyone_gets_a_turn(seed: int) -> None:
    """Random holds, turn ends, own turns, stops and changes to the mode, without a daemon."""
    rng, mode = random.Random(seed), ThrottledMode()
    working: set[str] = set()
    waiting: list[str] = []

    def starts(agent_id: str):
        def start() -> None:
            assert waiting.pop(0) == agent_id, "first come, first served"
            working.add(agent_id)

        return start

    for _ in range(300):
        agent_id = f"s-{rng.randrange(8)}"
        action = rng.choice(["ask", "end", "stop", "mode"])
        if action == "ask" and agent_id not in working and agent_id not in waiting:
            waiting.append(agent_id)
            mode.hold(agent_id, starts(agent_id))
        elif action == "end" and agent_id in working:
            working.discard(agent_id)
            mode.follow(agent_id, is_working=False, can_wait=True)
        elif action == "stop":
            working.discard(agent_id)
            waiting[:] = [other for other in waiting if other != agent_id]
            mode.follow(agent_id, is_working=False, can_wait=False)
        elif action == "mode":
            mode.set(rng.random() < 0.7, rng.randrange(1, 4))
        view = mode.view()
        assert (view["working"], view["waiting"]) == (len(working), len(waiting))
        has_place = not view["on"] or len(working) < view["agents"]
        assert not waiting or not has_place, "nobody waits while there is a place"
