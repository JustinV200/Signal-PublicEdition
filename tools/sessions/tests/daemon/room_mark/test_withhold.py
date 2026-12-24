"""An unmarked reader is shown none of a marked agent's text, through any op or relay note."""

import json
from pathlib import Path

import pytest
from support.live_claude import UNUSED_INBOX, LiveEntry
from support.marked import ROOM, mark_of, start_main, start_manager

from claude_sessions.daemon.background import approval_relay, question_relay
from claude_sessions.daemon.room_mark import Cause, RoomMark
from claude_sessions.daemon.session import name_is_room_text, views
from claude_sessions.daemon.tree import build
from claude_sessions.daemon.tree.subagents import REGISTRY
from claude_sessions.ipc import DaemonRequestError

pytestmark = pytest.mark.asyncio

SECRET = "ROOMTEXT"


async def _marked_with_text(daemon, repo: Path, monkeypatch) -> str:
    """A marked manager whose every text field holds SECRET, with a wait and a subagent."""
    agent_id = await start_manager(daemon, repo, room_text=ROOM, prompt="a job")
    record = daemon.manager.session(agent_id).record
    for field in ("name", "repo_name", "current_task", "next_step", "error", "branch", "model",
                  "last_handoff", "worktree"):  # fmt: skip
        setattr(record, field, SECRET)
    record.last_texts[:] = [SECRET]
    monkeypatch.setattr(
        REGISTRY,
        "nodes",
        lambda session: [{"description": SECRET}] if session.record.id == agent_id else [],
    )
    await daemon.call("add_wait", agent=agent_id, what=SECRET, in_minutes=60)
    return agent_id


# op -> its args for a marked agent (wait is the id of its open wait).
OPS = {
    "status": lambda agent, wait: {"id": agent, "last_n": 10},
    "tree": lambda agent, wait: {},
    "list": lambda agent, wait: {},
    "list_live": lambda agent, wait: {},
    "clear": lambda agent, wait: {"id": agent},
    "compact": lambda agent, wait: {"id": agent},
    "stop": lambda agent, wait: {"id": agent},
    "remove_agent": lambda agent, wait: {"id": agent},
    "report_progress": lambda agent, wait: {"id": agent, "pct": 5, "next": SECRET},
    "cancel_wait": lambda agent, wait: {"id": wait},
    "note_interaction": lambda agent, wait: {"id": agent},
    "send": lambda agent, wait: {"id": agent, "prompt": "hello"},
    "stop_and_send": lambda agent, wait: {"id": agent, "prompt": "hello"},
    "resume": lambda agent, wait: {"session": agent, "prompt": "hello"},
}
READERS = ["main", "outside", "outside reading"]


@pytest.mark.parametrize("reader", READERS)
@pytest.mark.parametrize("op", OPS)
async def test_no_agent_text_reaches_an_unmarked_reader(
    fake_adapter_daemon, repo: Path, short_tmp: Path, monkeypatch, op: str, reader: str
) -> None:
    daemon = fake_adapter_daemon
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(short_tmp))
    await daemon.run_context()
    main = await start_main(daemon, repo)
    marked = await _marked_with_text(daemon, repo, monkeypatch)
    ((wait,),) = [daemon.manager.waits.views(marked)]
    assert SECRET in json.dumps(await daemon.call("tree"))  # The console sees it.
    if op in ("resume", "list_live"):
        await daemon.call("stop", id=marked)
    if op == "list_live":
        claude_id = daemon.manager.session(marked).record.claude_session_id
        LiveEntry(
            short_tmp / "sessions", repo, UNUSED_INBOX, session_id=claude_id, name=SECRET
        ).write()
    args = OPS[op](marked, wait["id"])
    args["sender"] = main if reader == "main" else "outside"
    if reader == "outside reading" and op == "status":
        args["read_room_text"] = True

    reply = await daemon.call(op, **args)

    assert SECRET not in json.dumps(reply)
    if op not in ("note_interaction", "remove_agent"):
        assert "has read room text" in json.dumps(reply)
    assert await mark_of(daemon, main) is None


@pytest.mark.parametrize("kind", ["approval", "question"])
@pytest.mark.parametrize("is_main_marked", [False, True], ids=["unmarked main", "marked main"])
async def test_a_relay_note_withholds_from_an_unmarked_main(
    fake_adapter_daemon, repo: Path, kind: str, is_main_marked: bool
) -> None:
    daemon = fake_adapter_daemon
    main = await start_main(daemon, repo, **({"room_text": ROOM} if is_main_marked else {}))
    marked = await start_manager(daemon, repo, room_text=ROOM)
    daemon.manager.session(marked).record.name = SECRET
    event = {
        "type": kind, "agent": marked, "id": "a-0123abcd", "tool": SECRET, "description": SECRET,
        "questions": [{"question": SECRET, "header": "h", "options": [], "multi_select": False,
                       "recommended": None}],
    }  # fmt: skip
    relay = approval_relay.relay if kind == "approval" else question_relay.relay

    await relay(daemon.manager, event)

    main_session = daemon.adapter.sessions[0]  # Main was started first.
    await daemon.until(lambda: len(main_session.prompts) > 1)
    note = main_session.prompts[-1]
    if is_main_marked:
        assert SECRET in note
    else:
        assert SECRET not in note
        assert note.startswith(f"Agent {marked} ")
        assert "a-0123abcd" in note and "Don't answer it for them" in note
    assert (await mark_of(daemon, main) is None) is not is_main_marked


async def test_a_marked_main_sees_it_all(fake_adapter_daemon, repo: Path, monkeypatch) -> None:
    daemon = fake_adapter_daemon
    main = await start_main(daemon, repo, room_text=ROOM)
    marked = await _marked_with_text(daemon, repo, monkeypatch)
    status = await daemon.call("status", id=marked, last_n=10, sender=main)
    assert status["last_texts"] == [SECRET] and "withheld" not in status


async def test_main_cant_answer_what_it_cant_see(make_daemon) -> None:
    daemon = await make_daemon()
    await daemon.set_presence("fresh")
    main = (await daemon.call("ensure_main", repo=str(daemon.repo)))["id"]
    await daemon.call("approve", id=(await daemon.next_approval())["id"], allow=True)
    await daemon.call("create_manager", repo=str(daemon.repo), prompt="push", room_text=ROOM)
    approval = (await daemon.next_approval())["id"]
    with pytest.raises(DaemonRequestError, match="haven't seen what this asks"):
        await daemon.call("approve", id=approval, allow=True, sender=main)
    assert (await daemon.call("approve", id=approval, allow=True))["answered"]

    daemon.question_input = {
        "questions": [{"question": "Which?", "header": "h", "multiSelect": False,
                       "options": [{"label": "a", "description": ""},
                                   {"label": "b", "description": ""}]}]
    }  # fmt: skip
    await daemon.call("create_manager", repo=str(daemon.repo), prompt="ask", room_text=ROOM)
    question = (await daemon.next_question())["id"]
    with pytest.raises(DaemonRequestError, match="haven't seen what this asks"):
        await daemon.call("answer_question", id=question, skipped=True, sender=main)
    assert (await daemon.call("answer_question", id=question, skipped=True))["answered"]


async def test_a_new_field_is_left_out(fake_adapter_daemon, repo: Path, monkeypatch) -> None:
    daemon = fake_adapter_daemon
    main = await start_main(daemon, repo)
    marked = await start_manager(daemon, repo, room_text=ROOM)
    original = views.agent_node

    def with_more(session, waits=None) -> dict:
        node = original(session, waits)
        if session.record.id != marked:
            return node
        return {**node, "added_later": SECRET, "ctx_pct": {"text": SECRET}}

    monkeypatch.setattr(views, "agent_node", with_more)
    monkeypatch.setattr(build, "agent_node", with_more)
    for op, args in [("status", {"id": marked}), ("tree", {})]:
        assert SECRET not in json.dumps(await daemon.call(op, sender=main, **args))
        assert SECRET in json.dumps(await daemon.call(op, **args))


@pytest.mark.parametrize(
    ("cause", "at", "is_room_text"),
    [
        (Cause.ROOM_TEXT, "later", False),
        (Cause.ROOM_TEXT, "birth", True),
        (Cause.ROOM_TEXT, None, True),
        (Cause.AGENT, "before", True),
        (Cause.UNKNOWN_HISTORY, "birth", False),
    ],
)
async def test_names_stay_when_the_mark_came_later(
    fake_adapter_daemon, repo: Path, cause, at, is_room_text: bool
) -> None:
    daemon = fake_adapter_daemon
    main = await start_main(daemon, repo)
    agent_id = await start_manager(daemon, repo, name="builder")
    record = daemon.manager.session(agent_id).record
    record.branch = "mgr/builder"
    times = {"later": record.created_at + 1, "birth": record.created_at, None: None,
             "before": record.created_at - 1}  # fmt: skip
    record.add_mark(RoomMark(cause, ROOM, at=times[at]))

    status = await daemon.call("status", id=agent_id, sender=main)

    assert name_is_room_text(record) is is_room_text
    assert status["name_is_room_text"] is is_room_text
    is_hidden = cause is not Cause.UNKNOWN_HISTORY
    assert ("withheld" in status) is is_hidden
    assert ("name" in status and "branch" in status) is not is_room_text


async def test_list_live_hides_a_removed_marked_conversation(
    fake_adapter_daemon, repo: Path, short_tmp: Path, monkeypatch
) -> None:
    daemon = fake_adapter_daemon
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(short_tmp))
    main = await start_main(daemon, repo)
    marked = await start_manager(daemon, repo, room_text=ROOM)
    claude_id = daemon.manager.session(marked).record.claude_session_id
    await daemon.call("remove_agent", id=marked)
    LiveEntry(short_tmp / "sessions", repo, UNUSED_INBOX, session_id=claude_id, name=SECRET).write()

    [row] = await daemon.call("list_live", sender=main)

    assert SECRET not in json.dumps(row) and "cwd" not in row
    assert SECRET in json.dumps(await daemon.call("list_live"))  # The console sees it.


async def test_a_launch_gets_the_name_unless_it_may_be_a_rooms(
    fake_adapter_daemon, repo: Path
) -> None:
    daemon = fake_adapter_daemon
    await start_manager(daemon, repo, name="builder")
    assert daemon.adapter.sessions[-1].spec.name == "builder"

    await start_manager(daemon, repo, name=SECRET, room_text=ROOM)
    assert daemon.adapter.sessions[-1].spec.name == ""
