"""Moving an agent to another source: the move, going back, Stop, messages and the checks.

A real daemon over two fake agents (support.switching). The long time limits are shortened
where a test waits one out.
"""

import asyncio
import json
from pathlib import Path

import pytest
import pytest_asyncio
from support.switching import TARGET, TARGET_LABEL, silent, turn_local_on, two_sources

from claude_sessions.agents import (
    AssistantText,
    ContextUsage,
    Question,
    SessionIdentified,
    TextDelta,
    ToolCall,
    ToolUse,
    TurnEnded,
)
from claude_sessions.daemon import SessionError
from claude_sessions.daemon.context import forget_band
from claude_sessions.daemon.lifecycle import switch, switch_checks
from claude_sessions.daemon.main_relay.relay import tell_main_needs_owner
from claude_sessions.daemon.tree import REGISTRY
from claude_sessions.ipc import DaemonRequestError

pytestmark = pytest.mark.asyncio

KEPT = "It keeps Claude's default and its conversation."
USED_UP = json.dumps(
    {
        "verdict": "pause",
        "code": "over_limit",
        "reason": "",
        "windows": {
            "seven_day": {"used_pct": 100, "resets_at": "2099-01-01T09:00:00Z", "is_fresh": True}
        },
    }
).encode()


class Rig:
    """One daemon with a main on the fake Claude, ready to move to the fake local agent."""

    def __init__(self, daemon, claude, local, repo: Path) -> None:
        self.daemon, self.claude, self.local, self.repo = daemon, claude, local, repo
        self.agent = ""

    async def start(self) -> None:
        main = await self.daemon.call("ensure_main", repo=str(self.repo))
        self.agent = main["id"]
        await self.daemon.wait_for_state(self.agent, "idle")

    @property
    def session(self):
        return self.daemon.manager.session(self.agent)

    @property
    def record(self):
        return self.session.record

    @property
    def old(self):
        return self.claude.sessions[0]

    async def switch(self) -> dict:
        return await self.daemon.call("switch_model", agent=self.agent, model=TARGET)

    async def phase(self, name: str) -> None:
        await self.daemon.until(
            lambda: self.session.hold is not None and self.session.hold.phase.value == name
        )

    async def starting(self):
        """Switch with a silent new model; returns its session once it has its prompt."""
        self.local.reply = silent
        await self.switch()
        await self.daemon.until(lambda: self.local.sessions and self.local.sessions[0].prompts)
        return self.local.sessions[0]

    async def settled(self) -> None:
        await self.daemon.until(
            lambda: (
                self.session.hold is None
                and self.record.state.value in ("idle", "error", "stopped")
                and self.session.queued_count == 0
            )
        )

    def line(self) -> str | None:
        note = self.session.switch_note
        return None if note is None else note.text

    def saved(self) -> tuple[str | None, str]:
        """The model and conversation the file on disk names for the agent."""
        data = json.loads(self.daemon.records_file.read_text(encoding="utf-8"))
        (record,) = [one for one in data["agents"] if one["id"] == self.agent]
        return record["model"], record["claude_session_id"]

    def is_back(self, before: tuple[str | None, str]) -> None:
        """The agent runs its old conversation again, on its old model."""
        assert self.saved() == before
        assert self.claude.sessions[-1].spec.resume == before[1]
        assert self.claude.sessions[-1].prompts[0].startswith("Signal tried to move you")
        assert self.local.sessions == [] or self.local.sessions[-1].is_gone


async def new_rig(daemon, repo: Path) -> Rig:
    """The test daemon run again over the two fake agents, with main on Claude."""
    router, claude, local = two_sources()
    daemon.adapter = router
    await daemon.crash_and_restart()
    one = Rig(daemon, claude, local, repo)
    await one.start()
    return one


@pytest_asyncio.fixture
async def rig(daemon, repo: Path, model_settings: Path, monkeypatch) -> Rig:
    turn_local_on(model_settings, monkeypatch)
    return await new_rig(daemon, repo)


# The move


async def test_record_unchanged_until_first_answer(rig: Rig) -> None:
    before = (rig.record.model, rig.record.claude_session_id)
    new = await rig.starting()
    new.emit(ContextUsage(500, 1000), AssistantText("thinking out loud"))
    await asyncio.sleep(0.05)

    assert rig.saved() == before and rig.record.ctx_pct is None
    assert rig.session.hold is not None
    new.emit(TextDelta("m1", "Hi"))
    await rig.daemon.until(lambda: rig.session.hold is None)

    assert rig.saved() == (TARGET, new.session_id)


async def test_move_changes_all_fields_and_saves(rig: Rig) -> None:
    record = rig.record
    record.ctx_pct, record.compaction_count, record.last_handoff = 40.0, 3, "old.md"
    new = await rig.starting()
    new.emit(TextDelta("m1", "Hi"))  # A delta saves nothing by itself.
    await rig.daemon.until(lambda: rig.session.hold is None)

    assert rig.saved() == (TARGET, new.session_id)
    assert (record.model_why, record.ctx_pct, record.compaction_count) == (
        "You picked it.",
        None,
        0,
    )
    assert (record.cli_total_usd, record.last_handoff) == (0.0, None)


@pytest.mark.parametrize("answer", ["delta", "tool", "approval", "question", "good turn"])
async def test_delta_tool_approval_question_and_good_turn_each_count(rig: Rig, answer) -> None:
    new = await rig.starting()

    if answer == "delta":
        new.emit(TextDelta("m1", "Hi"))
    elif answer == "tool":
        new.emit(ToolUse("tu1", "Read", {}))
    elif answer == "approval":
        await new.decide(ToolCall("Bash", {"command": "ls"}, None))
    elif answer == "question":
        await new.ask((Question("Which?", "", (), False, None),))
    else:
        new.emit(TurnEnded(new.session_id, "", False, None, None))

    await rig.daemon.until(lambda: rig.session.hold is None)
    assert rig.saved() == (TARGET, new.session_id)


async def test_error_text_then_error_turn_goes_back(rig: Rig) -> None:
    before = rig.saved()
    new = await rig.starting()

    new.emit(AssistantText("You've hit your weekly limit"))
    new.emit(TurnEnded(new.session_id, "", True, "rate limit", None))
    await rig.settled()

    rig.is_back(before)
    assert rig.line() == f"Couldn't switch to {TARGET_LABEL}: rate limit. {KEPT}"


async def test_answer_buffered_behind_a_failure_doesnt_move(rig: Rig) -> None:
    before = rig.saved()
    new = await rig.starting()

    failed = TurnEnded(new.session_id, "", True, "rate limit", None)
    new.emit(failed, TextDelta("m1", "Hi"))  # Both queued before the switch can act.
    await rig.settled()

    rig.is_back(before)


async def test_restart_after_move_continues_new_conversation(rig: Rig) -> None:
    await rig.switch()
    await rig.settled()
    moved = rig.saved()
    for prompt in ("one", "two"):
        await rig.daemon.call("send", id=rig.agent, prompt=prompt)
        await rig.settled()

    await rig.daemon.manager.stop_all()
    await rig.daemon.crash_and_restart()
    await rig.daemon.call("restart", id=rig.agent)

    assert moved[0] == TARGET and rig.saved() == moved
    assert rig.local.sessions[-1].spec.resume == moved[1]


async def test_old_conversation_named_in_note_and_file(rig: Rig) -> None:
    old = rig.record.claude_session_id
    events = rig.daemon.bus.subscribe("test")
    await rig.switch()
    await rig.settled()

    notes = []
    async with asyncio.timeout(5):
        async for event in events:
            if event["type"] == "note":
                notes.append(event["text"])
                if event["text"].startswith("Moved to"):
                    break
    events.close()
    assert f"Moved to {TARGET_LABEL}. The old conversation is kept: {old}." in notes
    prompt = rig.local.sessions[0].prompts[0]
    assert old not in prompt and "<notes>\nfake: You're about to be replaced" in prompt
    (doc,) = (Path(switch.load_settings().state_dir) / "handoffs").iterdir()
    head = doc.read_text(encoding="utf-8").splitlines()[:2]
    assert head == ["Old model: Claude's default", f"Old conversation: {old}"]
    assert str(doc.parent) not in prompt  # A local agent can't read it, and no path is needed.


async def test_context_band_cleared(rig: Rig, monkeypatch) -> None:
    forgotten = []
    monkeypatch.setattr(switch, "forget_band", forgotten.append)
    await rig.switch()
    await rig.daemon.until(lambda: forgotten == [rig.agent])
    forget_band(rig.agent)  # With no keeper running it does nothing.


# Going back


@pytest.mark.parametrize("how", ["open", "launch", "start", "exit", "error", "silent"])
async def test_error_exit_and_silence_each_go_back(rig: Rig, monkeypatch, how) -> None:
    before = rig.saved()
    monkeypatch.setattr(switch, "ANSWER_LIMIT_S", 0.2)
    rig.local.reply = silent
    if how == "open":
        rig.local.open_error = SessionError("no such model")
    elif how == "launch":
        rig.local.open_error = OSError("can't run C:\\tools\\opencode.exe")
    elif how == "start":
        rig.local.on_open = lambda s: setattr(s, "start_error", RuntimeError("won't load"))
    await rig.switch()
    if how in ("exit", "error"):
        await rig.daemon.until(lambda: rig.local.sessions and rig.local.sessions[0].prompts)
        new = rig.local.sessions[0]
        if how == "exit":
            new.die()
        else:
            new.emit(TurnEnded(new.session_id, "", True, "boom", None))

    await rig.settled()

    rig.is_back(before)
    assert rig.line().startswith(f"Couldn't switch to {TARGET_LABEL}: ") and KEPT in rig.line()
    assert "C:\\" not in rig.line()
    assert rig.record.state.value == "idle" and rig.record.error is None


async def test_answer_during_close_ignored(rig: Rig, monkeypatch) -> None:
    before = rig.saved()
    monkeypatch.setattr(switch, "ANSWER_LIMIT_S", 0.1)
    rig.local.on_open = lambda s: s.during_close.append(TextDelta("m1", "too late"))

    await rig.starting()
    await rig.settled()

    rig.is_back(before)


async def test_late_session_id_ignored(rig: Rig) -> None:
    before = rig.saved()
    late = [SessionIdentified("late-id"), ContextUsage(900, 1000)]
    rig.old.during_close = [*late, TurnEnded("late-id", "", True, "closing", 3.0)]
    new = await rig.starting()

    assert rig.saved() == before and rig.record.ctx_pct is None
    assert rig.record.state.value == "working" and rig.record.error is None
    new.during_close = [SessionIdentified("later-id")]
    await rig.daemon.call("interrupt", id=rig.agent)
    await rig.settled()

    rig.is_back(before)


async def test_failed_return_is_error_and_keeps_old_conversation(rig: Rig) -> None:
    before = rig.saved()
    new = await rig.starting()
    rig.claude.open_error = SessionError("Claude is off")

    new.die()
    await rig.settled()

    assert rig.saved() == before and rig.record.state.value == "error"
    assert not rig.session.is_live
    assert "but couldn't start again: Claude is off. Its notes are in " in rig.line()
    assert rig.line().endswith(".md.")


@pytest.mark.parametrize("phase", ["writing_notes", "starting", "returning"])
async def test_interrupt_in_each_phase(rig: Rig, phase) -> None:
    before = rig.saved()
    gate = asyncio.Event()
    if phase == "writing_notes":
        rig.old.reply = silent
        await rig.switch()
        await rig.daemon.until(lambda: len(rig.old.prompts) == 2)
    else:
        new = await rig.starting()
        if phase == "returning":
            new.close_gate = gate
            new.die()
            await rig.phase("returning")

    await rig.daemon.call("interrupt", id=rig.agent)
    gate.set()
    await rig.settled()

    assert rig.saved() == before
    if phase == "writing_notes":
        assert rig.local.sessions == [] and rig.session.agent is rig.old
    else:
        rig.is_back(before)
    off = f"Switch stopped. {KEPT}"
    assert (rig.line() == off) is (phase != "returning")


async def test_two_interrupts_dont_freeze(rig: Rig) -> None:
    before = rig.saved()
    await rig.starting()

    await rig.daemon.call("interrupt", id=rig.agent)
    await rig.daemon.call("interrupt", id=rig.agent)
    await rig.settled()

    assert rig.saved() == before and rig.record.state.value == "idle"
    await rig.daemon.call("send", id=rig.agent, prompt="still here?")
    await rig.daemon.until(lambda: "still here?" in rig.claude.sessions[-1].prompts)


# The notes


async def test_failed_notes_turn_ends_hold_then_errors(rig: Rig) -> None:
    before = rig.saved()
    rig.old.reply = lambda prompt, sid: [TurnEnded(sid, "", True, "used up", None)]

    await rig.switch()
    await rig.settled()

    assert rig.saved() == before and rig.record.state.value == "error"
    assert rig.line() == f"Couldn't switch to {TARGET_LABEL}: used up. {KEPT}"
    assert rig.local.sessions == []


async def test_old_process_dying_lets_keeper_restart_main(rig: Rig) -> None:
    before = rig.saved()
    await rig.daemon.run_main_keeper()
    rig.old.reply = silent
    await rig.switch()
    await rig.daemon.until(lambda: len(rig.old.prompts) == 2)

    rig.old.die()

    await rig.daemon.until(lambda: len(rig.claude.sessions) == 2)
    assert rig.claude.sessions[1].spec.resume == before[1]
    await rig.settled()
    assert rig.saved() == before and rig.local.sessions == []


async def test_notes_cant_be_written(rig: Rig, tmp_path: Path, monkeypatch) -> None:
    blocked = tmp_path / "a-file"
    blocked.write_text("x")
    monkeypatch.setenv("SESSIONS_STATE_DIR", str(blocked))

    await rig.switch()
    await rig.settled()

    assert rig.session.agent is rig.old and rig.local.sessions == []
    assert rig.line().startswith(f"Couldn't switch to {TARGET_LABEL}: ")


async def test_slow_or_empty_notes_keep_the_agent(rig: Rig, monkeypatch) -> None:
    monkeypatch.setattr(switch, "NOTES_LIMIT_S", 0.1)
    rig.old.reply = silent
    await rig.switch()
    await rig.settled()

    assert rig.old.interrupts == 1 and "took too long" in rig.line()
    rig.old.reply = lambda prompt, sid: [TurnEnded(sid, "", False, None, None)]
    await rig.switch()
    await rig.settled()

    assert "didn't write its notes" in rig.line() and rig.session.agent is rig.old


def start_subagent(agent: str) -> None:
    call = {"type": "tool_use", "agent": agent, "name": "Agent", "tool_use_id": "toolu_1"}
    REGISTRY.apply({**call, "input": {"description": "Check the setup"}})


async def test_subagent_started_in_notes_refused(rig: Rig) -> None:
    rig.old.reply = silent
    await rig.switch()
    await rig.daemon.until(lambda: len(rig.old.prompts) == 2)

    start_subagent(rig.agent)
    rig.old.emit(AssistantText("notes"), TurnEnded(rig.old.session_id, "", False, None, None))
    await rig.settled()

    assert rig.local.sessions == [] and not rig.old.is_gone
    assert "one of its subagents is" in rig.line()


# The checks


async def test_subagent_from_earlier_process_doesnt_block(rig: Rig) -> None:
    REGISTRY.nodes(rig.session)  # Loads this conversation's saved subagents (none).
    start_subagent(rig.agent)
    with pytest.raises(DaemonRequestError, match="one of its subagents is"):
        await rig.switch()

    await rig.daemon.call("stop", id=rig.agent)
    await asyncio.sleep(0.02)  # Past the clock's tick.
    await rig.daemon.call("resume", session=rig.agent, prompt="again")
    await rig.settled()

    assert await rig.switch() == {"state": "started", "label": TARGET_LABEL}
    await rig.settled()


async def test_reload_under_way_refused(rig: Rig) -> None:
    gate = asyncio.Event()
    rig.old.close_gate = gate
    reload = asyncio.create_task(rig.daemon.call("reload_tools"))
    await rig.daemon.until(lambda: rig.session.agent is None)

    with pytest.raises(DaemonRequestError, match="It isn't running"):
        await rig.switch()

    gate.set()
    await reload


@pytest.mark.parametrize(
    ("current", "words"),
    [
        (None, "Claude is used up until Thu 09:00, so it can't write its notes."),
        (TARGET, "Claude is used up until Thu 09:00."),
    ],
)
async def test_used_up_target_and_source_refused(rig: Rig, monkeypatch, current, words) -> None:
    if current:
        await rig.switch()
        await rig.settled()

    async def used_up(args, stdin, timeout_s) -> bytes:
        return USED_UP

    monkeypatch.setattr("claude_sessions.daemon.usage_guard.check.run_usage_command", used_up)
    switch_checks.read_usage.__globals__["forget"]()
    target = "sonnet" if current else TARGET

    with pytest.raises(DaemonRequestError) as error:
        await rig.daemon.call("switch_model", agent=rig.agent, model=target)

    # "Thu" depends on the PC's zone and the date: only the words around it are fixed.
    start, end = words.split("Thu 09:00")
    assert str(error.value).startswith(start) and str(error.value).endswith(end)
    assert rig.session.hold is None


async def test_unknown_usage_allowed(rig: Rig, monkeypatch) -> None:
    async def broken(args, stdin, timeout_s) -> bytes:
        raise OSError("no usage tool")

    monkeypatch.setattr("claude_sessions.daemon.usage_guard.check.run_usage_command", broken)

    assert (await rig.switch())["state"] == "started"


# Messages


async def test_queue_survives_both_launches(rig: Rig) -> None:
    new = await rig.starting()
    sent = await rig.daemon.call("send", id=rig.agent, prompt="later")
    assert sent["queued"]

    new.die()
    await rig.settled()

    assert rig.claude.sessions[-1].prompts[1:] == ["later"]


@pytest.mark.parametrize("is_moved", [True, False])
async def test_message_reaches_the_model_that_stays(rig: Rig, is_moved) -> None:
    new = await rig.starting()
    await rig.daemon.call("send", id=rig.agent, prompt="first")
    await rig.daemon.call("stop_and_send", id=rig.agent, prompt="now")
    assert new.interrupts == 0 and len(new.prompts) == 1

    new.reply = lambda p, sid: [TurnEnded(sid, "", False, None, None)]
    if is_moved:
        new.emit(TurnEnded(new.session_id, "", False, None, None))
    else:
        new.die()
    await rig.settled()

    stays = new if is_moved else rig.claude.sessions[-1]
    assert stays.prompts[1:] == ["now", "first"]


async def test_a_switch_never_waits_for_a_place_but_a_message_after_it_does(rig: Rig) -> None:
    rig.claude.reply = silent
    manager = rig.daemon.manager
    ids = [
        (await rig.daemon.call("start", repo=str(rig.repo), prompt=text))["id"]
        for text in ("moves", "works")
    ]
    moves, works = ids
    old = manager.session(moves).agent
    await rig.daemon.until(lambda: old.prompts == ["moves"])
    old.reply = lambda p, sid: [AssistantText("notes"), TurnEnded(sid, "notes", False, None, None)]
    old.emit(TurnEnded(old.session_id, "", False, None, None))
    await rig.daemon.wait_for_state(moves, "idle")
    await rig.daemon.call("throttled_mode", on=True, agents=1)
    late = await rig.daemon.call("start", repo=str(rig.repo), prompt="waits")
    with pytest.raises(DaemonRequestError, match="hasn't begun"):  # It has nothing to move.
        await rig.daemon.call("switch_model", agent=late["id"], model=TARGET)

    rig.local.reply = silent
    await rig.daemon.call("switch_model", agent=moves, model=TARGET)
    await rig.daemon.until(lambda: rig.local.sessions and rig.local.sessions[0].prompts)
    new = rig.local.sessions[0]
    await rig.daemon.call("send", id=moves, prompt="later")
    new.emit(TurnEnded(new.session_id, "", False, None, None))
    await rig.daemon.until(lambda: manager.session(moves).waits_turn)

    assert manager.session(moves).record.model == TARGET and len(new.prompts) == 1
    await rig.daemon.call("stop", id=works)
    await rig.daemon.call("stop", id=late["id"])
    await rig.daemon.until(lambda: new.prompts[1:] == ["later"])


async def test_fired_wait_not_lost(rig: Rig) -> None:
    new = await rig.starting()

    await rig.daemon.call("send", id=rig.agent, prompt="[Signal wait] the tests ended")
    new.emit(TurnEnded(new.session_id, "", False, None, None))
    new.reply = lambda p, sid: [TurnEnded(sid, "", False, None, None)]
    await rig.settled()

    assert new.prompts[-1] == "[Signal wait] the tests ended"


async def test_send_cant_pass_the_queue(rig: Rig) -> None:
    rig.old.reply = silent
    await rig.switch()
    await rig.daemon.until(lambda: len(rig.old.prompts) == 2)
    await rig.daemon.call("send", id=rig.agent, prompt="first")
    rig.old.reply = lambda p, sid: [TurnEnded(sid, "", False, None, None)]

    # Called off and ended: the queued message is taken before anything else can get in.
    await rig.session.interrupt()
    await rig.daemon.until(lambda: rig.session.hold is None)
    await rig.session.send("second")
    await rig.settled()

    assert rig.old.prompts[2:] == ["first", "second"]


async def test_relay_reaches_main_between_processes(rig: Rig) -> None:
    gate = asyncio.Event()
    rig.old.close_gate = gate
    rig.local.reply = silent
    await rig.switch()
    await rig.phase("starting")
    assert rig.session.agent is None

    assert await tell_main_needs_owner(rig.daemon.manager, "s-1")
    assert rig.session.queued_count == 1
    gate.set()


async def test_line_cleared_by_owner_message_only(rig: Rig) -> None:
    rig.local.open_error = SessionError("no such model")
    await rig.switch()
    await rig.settled()
    assert rig.line()

    rig.daemon.manager.note_interaction(rig.agent)
    assert rig.line()
    rig.daemon.manager.note_interaction(rig.agent, is_owner_message=True)
    assert rig.line() is None


# Stop


@pytest.mark.parametrize("phase", ["writing_notes", "starting", "returning"])
async def test_stop_in_each_phase(rig: Rig, phase) -> None:
    before = rig.saved()
    gate = asyncio.Event()
    if phase == "writing_notes":
        rig.old.reply = silent
        await rig.switch()
        await rig.daemon.until(lambda: len(rig.old.prompts) == 2)
    else:
        new = await rig.starting()
        if phase == "returning":
            new.close_gate = gate
            new.die()
            await rig.phase("returning")

    stopping = asyncio.create_task(rig.daemon.call("stop", id=rig.agent))
    await asyncio.sleep(0.05)
    gate.set()
    await stopping
    await asyncio.sleep(0.05)

    assert rig.saved() == before and rig.record.state.value == "stopped"
    assert rig.session.hold is None and not rig.session.is_live
    assert all(one.is_closed for one in rig.local.sessions)
    assert len(rig.claude.sessions) == 1


async def test_stop_during_close_waits_for_it(rig: Rig) -> None:
    gate = asyncio.Event()
    rig.old.close_gate = gate
    await rig.switch()
    await rig.phase("starting")

    stopping = asyncio.create_task(rig.daemon.manager.stop(rig.agent))
    await asyncio.sleep(0.05)
    assert not stopping.done() and rig.session.is_live
    with pytest.raises(SessionError):
        await rig.daemon.manager.resume(rig.agent, "too soon")

    gate.set()
    await stopping
    assert rig.old.is_gone and rig.local.sessions == []


async def test_shutdown_between_processes(rig: Rig) -> None:
    gate = asyncio.Event()
    rig.old.close_gate = gate
    await rig.switch()
    await rig.phase("starting")

    stopping = asyncio.create_task(rig.daemon.manager.stop_all())
    await asyncio.sleep(0.05)
    gate.set()
    await stopping
    await asyncio.sleep(0.05)

    assert rig.local.sessions == [] and rig.record.state.value == "stopped"


async def test_auto_close_skips_switching(rig: Rig) -> None:
    manager = await rig.daemon.call("create_manager", repo=str(rig.repo), prompt="job")
    rig.agent = manager["id"]
    await rig.daemon.wait_for_state(rig.agent, "idle")
    rig.claude.sessions[-1].reply = silent
    await rig.switch()

    (node,) = rig.daemon.manager.tree()["managers"]

    assert node["activity"] == "active"
    assert node["model_switch"] == {
        "to_label": TARGET_LABEL,
        "state": "writing_notes",
        "text": f"Switching to {TARGET_LABEL}: writing notes…",
    }


async def test_main_keeper_stays_quiet(rig: Rig) -> None:
    await rig.daemon.run_main_keeper()
    new = await rig.starting()

    new.die()
    await rig.settled()

    assert len(rig.claude.sessions) == 2 and len(rig.local.sessions) == 1
    assert not any("failed" in note or "error" in note for note in await rig.daemon.drain_notes())


async def test_others_are_refused_mid_switch(rig: Rig) -> None:
    old = rig.record.claude_session_id
    new = await rig.starting()
    calls = [
        ("switch_model", {"agent": rig.agent, "model": TARGET}),
        ("set_model", {"agent": rig.agent, "model": "opus"}),
        ("compact", {"id": rig.agent}),
        ("clear", {"id": rig.agent}),
        ("restart", {"id": rig.agent}),
        ("resume", {"session": old, "prompt": "x"}),
    ]
    await rig.daemon.run_context()
    for op, args in calls:
        with pytest.raises(DaemonRequestError, match="It's switching models."):
            await rig.daemon.call(op, **args)

    status = await rig.daemon.call("ensure_main", repo=str(rig.repo))
    assert status["id"] == rig.agent and len(rig.local.sessions) == 1
    assert not new.is_closed


async def test_claude_agent_unchanged_with_other_sources_off(daemon, repo: Path) -> None:
    """Local off (the default): a switch is refused and nothing about the agent changes."""
    one = await new_rig(daemon, repo)
    before = (one.record.to_json(), one.session.agent)

    with pytest.raises(DaemonRequestError, match="Local models are off"):
        await one.switch()

    assert one.record.to_json() == before[0]
    assert one.session.agent is before[1] and one.session.hold is None
    await daemon.call("send", id=one.agent, prompt="hello")
    await daemon.wait_for_state(one.agent, "idle")
    assert one.old.prompts[-1] == "hello" and one.local.sessions == []
