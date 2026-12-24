"""Messages to a named manager: each starts, resumes or reloads it as needed and arrives once."""

import asyncio

import pytest
from support.marked import start_manager
from support.named import saving_reply, transcript
from support.switching import silent

from claude_sessions.agents import ToolUse, TurnEnded
from claude_sessions.daemon.fallback import trouble
from claude_sessions.daemon.named.wake import LOST_CHAT_WORDS
from claude_sessions.ipc import DaemonRequestError
from claude_sessions.repos import claude_projects

pytestmark = pytest.mark.asyncio


async def test_the_first_message_starts_it_with_the_owners_model_and_words(rig) -> None:
    rig.set_up(model="opus", instructions="Answer in {agent_id} words.")
    await rig.open()
    await rig.talk("hello")

    (process,) = rig.processes
    spec = process.spec
    assert (spec.model, spec.instructions) == ("opus", "Answer in {agent_id} words.")
    assert spec.session_id and spec.resume is None
    assert process.prompts == ["hello"]


async def test_it_resumes_its_conversation_after_a_stop_and_a_daemon_restart(rig) -> None:
    await rig.open()
    await rig.talk("one")
    conversation = rig.record.claude_session_id
    await rig.daemon.call("stop", id=rig.agent)
    await rig.talk("two")
    await rig.daemon.crash_and_restart()
    await rig.talk("three")

    specs = [process.spec for process in rig.processes]
    assert [spec.resume for spec in specs] == [None, conversation, conversation]
    assert rig.prompts == ["one", "two", "three"]


async def test_dying_before_its_first_reply_starts_it_fresh(rig, monkeypatch) -> None:
    await rig.open()
    rig.claude.reply = silent
    await rig.send("one")
    await rig.daemon.until(lambda: rig.prompts == ["one"])
    rig.processes[0].die()
    await rig.daemon.wait_for_state(rig.agent, "error")

    def in_use(folder: str, name: str) -> bool:
        raise PermissionError("in use")

    # It can't be told whether there is a conversation, so none is replaced.
    file = transcript(rig.record.claude_session_id)
    file.parent.mkdir(parents=True)
    with monkeypatch.context() as patched:
        patched.setattr(claude_projects, "_holds", in_use)
        await rig.send("two")
        await rig.daemon.until(lambda: rig.prompts == ["one", "two"])
    assert rig.processes[1].spec.resume == rig.record.claude_session_id
    await rig.daemon.call("stop", id=rig.agent)

    rig.claude.reply = saving_reply
    await rig.talk("three")
    assert rig.processes[2].spec.resume is None
    assert rig.processes[2].spec.session_id == rig.record.claude_session_id


async def test_the_owner_is_told_when_its_conversation_is_gone(rig) -> None:
    await rig.open()
    seen = []
    rig.daemon.bus.add_observer(seen.append)

    def told() -> list[str]:
        notes = [e for e in seen if e["type"] == "note" and e["agent"] == rig.agent]
        return [note["text"] for note in notes if note["text"] == LOST_CHAT_WORDS]

    await rig.talk("one")
    await rig.daemon.call("stop", id=rig.agent)
    await rig.talk("two")
    await rig.daemon.call("stop", id=rig.agent)
    assert told() == []  # Neither its first message nor an ordinary resume says it.

    transcript(rig.record.claude_session_id).unlink()
    await rig.talk("three")
    assert rig.processes[2].spec.resume is None and rig.processes[2].prompts == ["three"]
    await rig.talk("four")
    assert told() == [LOST_CHAT_WORDS]


async def test_a_message_while_it_closes_arrives(rig) -> None:
    await rig.open()
    await rig.talk("one")
    gate = rig.processes[0].close_gate = asyncio.Event()
    stopping = asyncio.create_task(rig.daemon.call("stop", id=rig.agent))
    await rig.daemon.until(lambda: rig.session.agent is None)
    sending = asyncio.create_task(rig.send("two"))
    await asyncio.sleep(0.05)
    assert len(rig.processes) == 1  # Never two processes on one conversation.

    gate.set()
    await asyncio.gather(stopping, sending)
    await rig.daemon.wait_for_state(rig.agent, "idle")
    assert rig.processes[1].prompts == ["two"]


async def test_one_closed_while_it_wakes_stays_closed(rig, monkeypatch) -> None:
    await rig.open()
    manager, is_checking, may_go = rig.daemon.manager, asyncio.Event(), asyncio.Event()

    async def slow_check(record) -> None:
        is_checking.set()
        await may_go.wait()

    monkeypatch.setattr(manager, "refuse_if_open_elsewhere", slow_check)
    sending = asyncio.create_task(rig.send("one"))
    await is_checking.wait()
    await rig.daemon.call("remove_agent", id=rig.agent)
    may_go.set()
    with pytest.raises(DaemonRequestError):
        await sending
    assert manager.all_sessions() == [] and rig.processes == []


async def test_messages_at_once_all_arrive_in_order(rig) -> None:
    await rig.open()
    manager, texts = rig.daemon.manager, ["a", "b", "c"]

    async def send_all() -> None:
        await asyncio.wait_for(asyncio.gather(*(manager.send(rig.agent, t) for t in texts)), 5)
        await rig.daemon.until(lambda: rig.prompts[-1] == texts[-1])
        await rig.daemon.wait_for_state(rig.agent, "idle")

    await send_all()  # Stopped: the first starts it, the others queue.
    assert rig.prompts == ["a", "b", "c"] and len(rig.processes) == 1

    rig.set_up(instructions="New words.")  # Idle: the first reloads it.
    texts = ["d", "e"]
    await send_all()
    assert len(rig.processes) == 2
    assert rig.processes[1].prompts == ["d", "e"]
    assert rig.processes[1].spec.instructions == "New words."
    assert rig.processes[1].spec.resume == rig.record.claude_session_id


async def test_changed_instructions_reach_it_after_a_failed_turn(rig) -> None:
    await rig.open()
    failed = [TurnEnded("x", "", True, "overloaded", None)]
    rig.claude.reply = lambda prompt, session_id: [*saving_reply(prompt, session_id)[:1], *failed]
    await rig.send("one")
    await rig.daemon.wait_for_state(rig.agent, "error")
    assert rig.session.agent is not None

    rig.claude.reply = saving_reply
    rig.set_up(instructions="New words.")
    await rig.talk("two")
    assert [process.prompts for process in rig.processes] == [["one"], ["two"]]
    assert rig.processes[1].spec.instructions == "New words."


async def test_instructions_too_long_to_start_it_with_leave_it_running(rig, monkeypatch) -> None:
    await rig.open()
    await rig.talk("one")
    # As the Claude adapter's on Windows (tests/agents/claude/test_command_line.py).
    monkeypatch.setattr(
        rig.claude,
        "length_refusal",
        lambda spec: "Shorten them." if len(spec.instructions or "") > 10 else None,
        raising=False,
    )
    rig.set_up(instructions="Much longer words.")
    sent = await rig.send("two")
    assert "Shorten them." in sent["not_reloaded"]
    await rig.daemon.wait_for_state(rig.agent, "idle")
    assert len(rig.processes) == 1 and rig.prompts == ["one", "two"]


@pytest.mark.parametrize("fails", ["to start", "after it began"])
async def test_a_local_one_resumes_only_a_conversation_that_began(rig, fails: str) -> None:
    rig.set_up(model="local/warm")
    await rig.open()
    rig.local.reply = silent
    if fails == "to start":
        rig.local.on_open = lambda one: setattr(one, "start_error", RuntimeError("no server"))
        await rig.send("one")
    else:
        await rig.send("one")
        await rig.daemon.until(lambda: rig.prompts == ["one"])
        rig.processes[0].die()
    await rig.daemon.wait_for_state(rig.agent, "error")
    await rig.daemon.crash_and_restart()

    rig.local.on_open = lambda one: None
    rig.local.reply = saving_reply
    await rig.talk("two")
    # Resuming one that never was would have the agent say it wasn't saved.
    is_resumed = rig.processes[1].spec.resume is not None
    assert is_resumed == (fails == "after it began")


async def test_a_deleted_setup_starts_without_its_words(rig) -> None:
    rig.set_up(instructions="Words.")
    await rig.open()
    rig.file.unlink()
    await rig.talk("hello")
    assert rig.processes[0].spec.instructions is None


async def test_nothing_starts_once_the_daemon_stops(rig, repo) -> None:
    await rig.open()
    await rig.talk("one")
    gate = rig.processes[0].close_gate = asyncio.Event()
    closing = asyncio.create_task(rig.daemon.manager.stop_all())
    await rig.daemon.until(lambda: rig.session.agent is None)
    sending = asyncio.create_task(rig.send("two"))  # Waits for the close, then must not start.
    await asyncio.sleep(0.05)
    gate.set()
    await closing
    with pytest.raises(DaemonRequestError, match="stopping"):
        await sending
    for op, args in (("send", {"id": rig.agent, "prompt": "x"}), ("open_named", {"name": "Desk"}),
                     ("create_manager", {"repo": str(repo), "prompt": "x"})):  # fmt: skip
        with pytest.raises(DaemonRequestError):
            await rig.daemon.call(op, **args)
    assert len(rig.processes) == 1


async def test_only_its_events_say_named(rig, repo) -> None:
    await rig.open()
    seen = []
    rig.daemon.bus.add_observer(seen.append)

    def with_tool(prompt, session_id):
        return [ToolUse("tu", "Read", {}), *saving_reply(prompt, session_id)]

    rig.claude.reply = with_tool
    await rig.talk("hello")
    other = await start_manager(rig.daemon, repo)
    calls = {event["agent"]: event.get("named") for event in seen if event["type"] == "tool_use"}
    assert calls == {rig.agent: True, other: None}


async def test_a_local_one_never_moves_by_itself(rig) -> None:
    rig.set_up(model="local/warm")
    await rig.open()
    rig.local.reply = silent
    await rig.send("one")
    await rig.daemon.until(lambda: rig.prompts == ["one"])
    rig.processes[0].die()
    await rig.daemon.wait_for_state(rig.agent, "error")
    with pytest.raises(DaemonRequestError, match="its owner picked"):
        await rig.daemon.call("move_off_local", id=rig.agent, reason="slow")
    assert not trouble._is_watched(rig.session)
    assert rig.claude.sessions == [] and rig.record.model == "local/warm"
