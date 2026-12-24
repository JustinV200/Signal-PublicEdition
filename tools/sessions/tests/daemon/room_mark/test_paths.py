"""The guard for new paths: every op has a decision, and each one that delivers text marks its
target before the text arrives, saving first."""

import dataclasses
from pathlib import Path
from types import SimpleNamespace

import pytest
from support.fakes import FakeAgentSession
from support.live_claude import LiveEntry, fake_inbox
from support.marked import ROOM, mark_of, saved_mark, start_main, start_manager
from support.transcripts import write_transcript

from claude_sessions.ipc import DaemonRequestError, op_registry

MARKS = "marks target"
WITHHELD = "withheld"
OWNER = "owner's window"
ROOM_RUN = "room run"
OP_DECISIONS: dict[str, str] = {
    **dict.fromkeys(
        ["send", "stop_and_send", "resume", "adopt", "create_manager", "start", "ensure_main",
         "answer_question"],
        MARKS,
    ),
    **dict.fromkeys(
        ["status", "tree", "list", "list_live", "clear", "compact", "stop", "remove_agent",
         "move_off_local",
         "report_progress", "cancel_wait", "approve", "note_interaction"],
        WITHHELD,
    ),
    "start_helper": MARKS,
    "owner_start": OWNER,
    "owner_start_result": "no text: a state and an id",
    "private_start": "no text: the console's, refused to any named sender",
    **dict.fromkeys(
        ["open_named", "named_models", "switch_named", "stop_named"],
        "no text: the console's, refused to any named sender",
    ),
    "room_run_start": ROOM_RUN,
    "room_request": ROOM_RUN,
    "room_run_stop": "no text: stops a room run",
    "room_run_result": "no text: the rooms tool's, no agent calls it",
    "room_run_tools": "no text: the rooms tool's, no agent calls it",
    "room_run_answer": "no text: the rooms tool's, no agent calls it",
    "room_run_question": "no text: shown to the owner only, under an id that is no agent's",
    "room_run_cost": "no text: numbers only",
    "room_request_result": "no text: the rooms tool's, no agent calls it",
    "add_wait": "no text: the caller's own words",
    "edit_wait": "no text: the caller's own words",
    "list_waits": "no text: the console's, no agent calls it",
    "tasks": "no text: the console's, no agent calls it",
    "subagent_transcript": "no text: the console's, no agent calls it",
    "remove_check": "no text: the console's, no agent calls it",
    "commands": "no text: the console's, no agent calls it",
    "list_models": "no text: model names, nothing about agents",
    "pin_check": "no text: a model file's name and hash, nothing about agents",
    "subscribe": "no text: the console's stream, no agent calls it",
    "update_agent": "no text: no agent tool calls it",
    "restart": "no text: the console's Restart button",
    "reload_tools": "no text: ids only",
    "interrupt": "no text: the console's, no agent calls it",
    "set_model": "no text: the console's, no agent calls it",
    "switch_options": "no text: the console's, no agent calls it",
    "switch_model": "no text: the console's, no agent calls it",
    "subagent_model": "no text: a fixed sentence and the agent's own words for its subagent",
    "mark_read": "no text: ids only",
    "pin_agent": "no text: ids only",
    "ping": "no text: nothing about agents",
    "shutdown": "no text: nothing about agents",
    "set_full_auto": "no text: a switch",
    "throttled_mode": "no text: a switch and a number",
    "viewers": "no text: a flag",
}  # fmt: skip


def test_every_op_has_a_decision() -> None:
    ops = op_registry()
    assert set(OP_DECISIONS) == set(ops)
    for name, decision in OP_DECISIONS.items():
        args = {arg.name for arg in ops[name].args}
        if decision == MARKS:
            assert {"room_text", "sender"} <= args, name
        if decision == WITHHELD:
            assert "sender" in args, name


# What the text's origin is -> the room, cause and whether it came through the sender.
ORIGINS = {
    "room": ({"room_text": ROOM}, ("room_text", ROOM, False)),
    "odd room": ({"room_text": "not a room"}, ("room_text", None, False)),
    "sender": ({}, ("agent", ROOM, True)),
}
TARGETS = [name for name, decision in OP_DECISIONS.items() if decision == MARKS]
# resume runs twice: a managed id, and a past conversation with no record.
CASES = [*TARGETS, "resume past"]


@pytest.mark.parametrize("origin", ORIGINS)
@pytest.mark.parametrize("case", CASES)
@pytest.mark.asyncio
async def test_a_marked_path_marks_its_target(
    fake_adapter_daemon, repo: Path, short_tmp: Path, monkeypatch, case: str, origin: str
) -> None:
    daemon = fake_adapter_daemon
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(short_tmp))
    sender = await start_manager(daemon, repo, room_text=ROOM)
    args, (cause, room, is_via) = ORIGINS[origin]
    args = args or {"sender": sender}
    at_delivery: list[dict | None] = []
    original = FakeAgentSession.send

    async def send(self, prompt: str) -> None:
        if "PAYLOAD" in prompt:
            at_delivery.append(saved_mark(daemon, self.session_id))
        await original(self, prompt)

    monkeypatch.setattr(FakeAgentSession, "send", send)

    async with fake_inbox() as inbox:
        target = await _deliver(daemon, repo, case, args, inbox, short_tmp)

    mark = await mark_of(daemon, target)
    assert (mark["cause"], mark["room"], mark["via"]) == (cause, room, sender if is_via else None)
    if case not in ("adopt", "answer_question"):
        await daemon.until(lambda: bool(at_delivery))
        assert at_delivery[0]["cause"] == cause
    claude_id = daemon.manager.session(target).record.claude_session_id
    assert saved_mark(daemon, claude_id)["cause"] == cause


async def _deliver(daemon, repo, case, args, inbox, config_dir) -> str:
    """Send PAYLOAD through one path; returns the id of the agent it reached."""
    if case in ("create_manager", "start"):
        reply = await daemon.call(case, repo=str(repo), prompt="PAYLOAD", **args)
        return reply["id"]
    if case == "ensure_main":
        reply = await daemon.call(case, repo=str(repo), prompt="PAYLOAD", **args)
        return reply["id"]
    if case == "adopt":
        entry = LiveEntry(config_dir / "sessions", repo, inbox.address).write()
        write_transcript(config_dir, repo, entry.session_id, "earlier work")
        return (await daemon.call("adopt", pid=entry.pid, prompt="PAYLOAD", **args))["id"]
    if case == "resume past":
        claude_id = "11111111-2222-3333-4444-555555555555"
        daemon.transcript_cwds[claude_id] = repo
        return (await daemon.call("resume", session=claude_id, prompt="PAYLOAD", **args))["id"]
    target = await start_manager(daemon, repo)
    if case == "start_helper":
        args = {"sender": target} | args  # A manager asks; the mark lands on its helper.
        return (await daemon.call(case, job="building", prompt="PAYLOAD", **args))["id"]
    if case == "resume":
        await daemon.call("stop", id=target)
        await daemon.call("resume", session=target, prompt="PAYLOAD", **args)
    elif case == "answer_question":
        router = SimpleNamespace(agent_of=lambda _: target, answer=lambda *_: True)
        daemon.manager._deps = dataclasses.replace(daemon.manager._deps, questions=router)
        await daemon.call("answer_question", id="q-0123abcd", skipped=True, **args)
    else:
        await daemon.call(case, id=target, prompt="PAYLOAD", **args)
    return target


@pytest.mark.parametrize("case", ["send", "resume", "adopt", "create_manager", "status"])
@pytest.mark.asyncio
async def test_a_failed_save_delivers_nothing_even_on_a_retry(
    fake_adapter_daemon, repo: Path, short_tmp: Path, monkeypatch, case: str
) -> None:
    daemon = fake_adapter_daemon
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(short_tmp))
    main = await start_main(daemon, repo)
    target = await start_manager(daemon, repo)
    if case == "resume":
        await daemon.call("stop", id=target)
    if case == "status":
        await daemon.call("send", id=target, prompt="ROOMTEXT", room_text=ROOM)
        await daemon.wait_for_state(target, "idle")
    store = daemon._store
    real_save = store.save

    def full_disk(records) -> None:
        raise OSError("disk full")

    def prompts() -> list[str]:
        return [p for session in daemon.adapter.sessions for p in session.prompts]

    async with fake_inbox() as inbox:
        entry = LiveEntry(short_tmp / "sessions", repo, inbox.address).write()
        write_transcript(short_tmp, repo, entry.session_id, "earlier work")
        calls = {
            "send": ("send", {"id": target, "prompt": "PAYLOAD", "room_text": ROOM}),
            "resume": ("resume", {"session": target, "prompt": "PAYLOAD", "room_text": ROOM}),
            "adopt": ("adopt", {"pid": entry.pid, "prompt": "PAYLOAD", "room_text": ROOM}),
            "create_manager": (
                "create_manager",
                {"repo": str(repo), "prompt": "PAYLOAD", "room_text": ROOM},
            ),
            "status": ("status", {"id": target, "sender": main, "read_room_text": True}),
        }
        op, args = calls[case]
        before = {session.record.id for session in daemon.manager.all_sessions()}
        monkeypatch.setattr(store, "save", full_disk)
        for _ in range(2):
            with pytest.raises(DaemonRequestError, match="nothing was sent or shown"):
                await daemon.call(op, **args)
        assert {session.record.id for session in daemon.manager.all_sessions()} == before
        assert "PAYLOAD" not in prompts() and not inbox.frames()

        monkeypatch.setattr(store, "save", real_save)
        await daemon.call(op, **args)


@pytest.mark.asyncio
async def test_a_marked_adopted_agent_calling_as_outside_is_still_marked(
    fake_adapter_daemon, repo: Path, short_tmp: Path, monkeypatch
) -> None:
    """Its MCP server has no agent id, so it names itself "outside"."""
    daemon = fake_adapter_daemon
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(short_tmp))
    main = await start_main(daemon, repo)
    target = await start_manager(daemon, repo)
    other = await start_manager(daemon, repo)
    async with fake_inbox() as inbox:
        entry = LiveEntry(short_tmp / "sessions", repo, inbox.address).write()
        write_transcript(short_tmp, repo, entry.session_id, "earlier work")
        adopted = (await daemon.call("adopt", pid=entry.pid, room_text=ROOM))["id"]

        for op in ("send", "stop_and_send"):
            with pytest.raises(DaemonRequestError, match="An adopted session"):
                await daemon.call(op, id=main, prompt="x", sender="outside")
        assert await mark_of(daemon, main) is None
        await daemon.call("send", id=target, prompt="x", sender="outside")
        await daemon.call("stop_and_send", id=other, prompt="x", sender="outside")
        made = await daemon.call("create_manager", repo=str(repo), prompt="x", sender="outside")
        for agent_id in (target, other, made["id"]):
            mark = await mark_of(daemon, agent_id)
            assert (mark["cause"], mark["via"], mark["room"]) == ("agent", adopted, ROOM)
        # The owner's console and a schedule name other senders, or none.
        await daemon.call("send", id=main, prompt="typed")
        await daemon.wait_for_state(main, "idle")
        await daemon.call("send", id=main, prompt="due", sender="scheduler")
        assert await mark_of(daemon, main) is None
        # It still reads as an outside session: it is shown no marked agent's text.
        status = await daemon.call("status", id=target, sender="outside")
        assert "withheld" in status
        # Stopped, or after a restart, while its session is still open elsewhere.
        for end in (lambda: daemon.call("stop", id=adopted), daemon.crash_and_restart):
            await end()
            with pytest.raises(DaemonRequestError, match="An adopted session"):
                await daemon.call("send", id=main, prompt="x", sender="outside")
        # Once that session is closed, others can write to main again.
        (short_tmp / "sessions" / f"{entry.pid}.json").unlink()
        await daemon.call("resume", session=main, prompt="x", sender="outside")
        assert await mark_of(daemon, main) is None
