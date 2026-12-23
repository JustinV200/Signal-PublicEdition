"""Who gets marked: the order of the rules, marks only going up, and what only reading does."""

import dataclasses
from pathlib import Path
from types import SimpleNamespace

import pytest
from support.marked import OTHER_ROOM, ROOM, mark_of, start_main, start_manager

from claude_sessions.daemon.room_mark import Cause, RoomMark
from claude_sessions.daemon.room_text import TextOrigin, incoming_mark
from claude_sessions.daemon.session import AgentRole
from claude_sessions.ipc import DaemonRequestError

NOW = 100.0


def _agent(
    agent_id: str,
    role: AgentRole = AgentRole.MANAGER,
    cause: Cause | None = None,
    can_control: bool = True,
):
    mark = None if cause is None else RoomMark(cause, OTHER_ROOM, at=1.0)
    record = SimpleNamespace(id=agent_id, role=role, room_mark=mark, claude_session_id=agent_id)
    return SimpleNamespace(record=record, can_control=can_control, is_live=True)


@pytest.mark.parametrize(
    ("origin", "main_cause", "is_new", "expected"),
    [
        (TextOrigin(ROOM, "marked"), None, False, (Cause.ROOM_TEXT, ROOM, None)),
        (TextOrigin("", None), None, False, (Cause.ROOM_TEXT, None, None)),
        (TextOrigin("not a room"), None, False, (Cause.ROOM_TEXT, None, None)),
        (TextOrigin(None, "marked"), None, False, (Cause.AGENT, OTHER_ROOM, "marked")),
        (TextOrigin(None, "main"), Cause.ROOM_TEXT, False, (Cause.AGENT, OTHER_ROOM, "m")),
        (TextOrigin(None, "plain"), Cause.ROOM_TEXT, False, None),
        (TextOrigin(None, None), Cause.ROOM_TEXT, True, (Cause.AGENT, OTHER_ROOM, "m")),
        (TextOrigin(None, "outside"), None, True, None),  # no adopted agent is marked
        # An agent's id with no record: removed since, or never known.
        (TextOrigin(None, "s-0badc0de"), None, False, (Cause.AGENT, None, "s-0badc0de")),
        (TextOrigin(None, "scheduler"), None, False, None),
        (TextOrigin(None, "adopted"), None, False, None),  # unknown_history doesn't spread
        (TextOrigin(None, None), Cause.UNKNOWN_HISTORY, True, None),
    ],
)
def test_incoming_mark(origin, main_cause, is_new, expected) -> None:
    sessions = {
        "m": _agent("m", AgentRole.MAIN, main_cause),
        "marked": _agent("marked", cause=Cause.AGENT),
        "adopted": _agent("adopted", cause=Cause.UNKNOWN_HISTORY),
        "plain": _agent("plain"),
    }
    mark = incoming_mark(sessions, origin, NOW, is_new=is_new)
    assert (None if mark is None else (mark.cause, mark.room, mark.via)) == expected


@pytest.mark.asyncio
async def test_a_mark_only_goes_up(fake_adapter_daemon, repo: Path) -> None:
    daemon = fake_adapter_daemon
    agent_id = await start_manager(daemon, repo)
    record = daemon.manager.session(agent_id).record
    record.add_mark(RoomMark(Cause.UNKNOWN_HISTORY, at=record.created_at))

    await daemon.call("send", id=agent_id, prompt="x", room_text=ROOM)
    await daemon.call("send", id=agent_id, prompt="y", room_text=OTHER_ROOM)
    record.add_mark(RoomMark(Cause.UNKNOWN_HISTORY))
    await daemon.call("update_agent", id=agent_id, name="renamed", current_task="t")

    mark = await mark_of(daemon, agent_id)
    assert (mark["cause"], mark["room"]) == ("room_text", ROOM)
    assert record.room_origin == ROOM


@pytest.mark.asyncio
async def test_a_marked_agent_cant_write_to_an_unmarked_main(
    fake_adapter_daemon, repo: Path
) -> None:
    daemon = fake_adapter_daemon
    main = await start_main(daemon, repo)
    marked = await start_manager(daemon, repo, room_text=ROOM)
    plain = await start_manager(daemon, repo)
    daemon.manager._deps = _with_questions(daemon.manager._deps, main)

    for op, args in [
        ("send", {"id": main, "prompt": "x"}),
        ("stop_and_send", {"id": main, "prompt": "x"}),
        ("resume", {"session": main, "prompt": "x"}),
        ("answer_question", {"id": "q-0123abcd", "skipped": True}),
    ]:
        with pytest.raises(DaemonRequestError, match="hasn't read room text"):
            await daemon.call(op, sender=marked, **args)
    assert await mark_of(daemon, main) is None

    gone = await start_manager(daemon, repo, room_text=ROOM)
    await daemon.call("remove_agent", id=gone)
    with pytest.raises(DaemonRequestError, match="hasn't read room text"):
        await daemon.call("send", id=main, prompt="x", sender=gone)
    await daemon.call("send", id=plain, prompt="x", sender=gone)
    assert (await mark_of(daemon, plain))["cause"] == "agent"
    plain = await start_manager(daemon, repo)

    await daemon.call("send", id=main, prompt="from the console")
    await daemon.wait_for_state(main, "idle")
    await daemon.call("send", id=main, prompt="from a manager", sender=plain)
    assert await mark_of(daemon, main) is None
    await daemon.wait_for_state(main, "idle")
    await daemon.call("send", id=main, prompt="room text", room_text=ROOM)
    await daemon.wait_for_state(main, "idle")
    await daemon.call("send", id=main, prompt="now it may", sender=marked)


def _with_questions(deps, asker: str):
    """deps with a question router whose one question is asker's."""
    router = SimpleNamespace(agent_of=lambda _: asker, answer=lambda *_: True)
    return dataclasses.replace(deps, questions=router)


@pytest.mark.asyncio
async def test_only_read_room_text_marks_the_reader(fake_adapter_daemon, repo: Path) -> None:
    daemon = fake_adapter_daemon
    main = await start_main(daemon, repo)
    marked = await start_manager(daemon, repo, room_text=ROOM, prompt="ROOMTEXT")
    plain = await start_manager(daemon, repo)

    for op, args in [("status", {"id": marked, "last_n": 10}), ("tree", {}), ("list", {})]:
        assert "ROOMTEXT" not in str(await daemon.call(op, sender=main, **args))
    await daemon.call("status", id=plain, sender=main, read_room_text=True)
    assert await mark_of(daemon, main) is None

    read = await daemon.call("status", id=marked, last_n=10, sender=main, read_room_text=True)

    assert "ROOMTEXT" in str(read["last_texts"])
    mark = await mark_of(daemon, main)
    assert (mark["cause"], mark["via"], mark["room"]) == ("agent", marked, ROOM)
