"""A session that answered a room is never opened again, whichever way it is asked for."""

import uuid
from pathlib import Path

import pytest
from support.live_claude import UNUSED_INBOX, LiveEntry
from support.transcripts import write_transcript

from claude_sessions.daemon.rooms.request_frame import request_prompt
from claude_sessions.daemon.rooms.run_launch import ROOM_TURN_HEADER
from claude_sessions.daemon.session import AgentRole
from claude_sessions.ipc import DaemonRequestError
from claude_sessions.repos import RoomAnswer, list_transcripts, room_answer

ROOM, MEMBER = "ab" * 32, "ef" * 32
# Built as the daemon builds them, so a change of words that loses the mark fails here.
AGENT_PROMPT = ROOM_TURN_HEADER.format(room=ROOM, mode="secure") + "\n\nhi"
REQUEST_PROMPT = request_prompt(ROOM, MEMBER, "help")
REFUSED = "That session answered a room, so it can't be opened as an agent."
UNSURE = "can't be checked for a room's text"
PROMPT = '{"type": "user", "message": {"content": "fix it"}}'
ROOM_LINE = '{"type": "user", "message": {"content": "[Signal room agent] Room x"}}'
# Transcripts that can't tell: a kill before the prompt, or damage ahead of a good conversation.
DAMAGED = {
    "no_prompt": '{"type": "queue-operation"}\n',
    "torn_first": f'{{"type": "us\n{PROMPT}\n',
    "blank_first": f"\n{PROMPT}\n",
    "nul_first": "\0" * 64 + f"\n{PROMPT}\n",
}


def write_lines(config_dir: Path, session_id: str, text: str) -> None:
    """A transcript with exactly this text, in the fake CLI's projects folder."""
    (config_dir / "projects" / "project").mkdir(parents=True, exist_ok=True)
    (config_dir / "projects" / "project" / f"{session_id}.jsonl").write_text(text, "utf-8")


@pytest.mark.asyncio
@pytest.mark.parametrize("prompt", [AGENT_PROMPT, REQUEST_PROMPT], ids=["agent", "request"])
@pytest.mark.parametrize("entry", ["resume", "resume_record", "restart", "adopt", "list"])
async def test_a_room_session_is_never_opened_again(
    fake_adapter_daemon,
    repo: Path,
    short_tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
    entry: str,
    prompt: str,
) -> None:
    daemon = fake_adapter_daemon
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(short_tmp))
    session_id = str(uuid.uuid4())
    write_transcript(short_tmp, repo, session_id, prompt)  # No run record anywhere.
    if entry == "list":
        ordinary = str(uuid.uuid4())
        write_transcript(short_tmp, repo, ordinary, "fix the parser", mtime=1.0)
        # The room's is newer, and doesn't use up the only place.
        assert [found.session_id for found in list_transcripts(repo, limit=1)] == [ordinary]
        return
    op, args = "resume", {"session": session_id, "prompt": "go"}
    if entry == "adopt":
        LiveEntry(short_tmp / "sessions", repo, UNUSED_INBOX, session_id=session_id).write()
        op, args = "adopt", {"claude_session_id": session_id}
    elif entry in ("resume_record", "restart"):
        # An agent's record that holds the session, as one adopted before this rule would.
        made = await daemon.call("create_manager", repo=str(repo), prompt="hi")
        await daemon.wait_for_state(made["id"], "idle")
        await daemon.call("stop", id=made["id"])
        record = daemon.manager.session(made["id"]).record
        record.claude_session_id = session_id
        args["session"] = made["id"]
        if entry == "restart":  # Without a handoff doc: from the transcript.
            op, args = "restart", {"id": made["id"]}
    before = (len(daemon.manager.all_sessions()), len(daemon.adapter.sessions))

    with pytest.raises(DaemonRequestError) as refused:
        await daemon.call(op, **args)

    assert REFUSED in str(refused.value)
    assert (len(daemon.manager.all_sessions()), len(daemon.adapter.sessions)) == before


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("agent", "shape"),
    [(agent, shape) for agent in ("main", "manager") for shape in DAMAGED]
    + [("main_with_handoff", "no_prompt")],  # Its transcript is never read: one case.
)
async def test_the_daemons_own_agents_come_back_from_a_damaged_transcript(
    fake_adapter_daemon,
    repo: Path,
    short_tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
    agent: str,
    shape: str,
) -> None:
    daemon = fake_adapter_daemon
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(short_tmp))
    op = "create_manager" if agent == "manager" else "ensure_main"
    made = await daemon.call(op, repo=str(repo), prompt="hi")
    await daemon.wait_for_state(made["id"], "idle")
    await daemon.call("stop", id=made["id"])
    record = daemon.manager.session(made["id"]).record
    write_lines(short_tmp, record.claude_session_id, DAMAGED[shape])
    if agent == "main_with_handoff":
        # The old transcript is never opened, so even a room's words there don't matter.
        write_lines(short_tmp, record.claude_session_id, ROOM_LINE)
        handoff = short_tmp / "handoff.md"
        handoff.write_text("# Handoff\n", encoding="utf-8")
        record.last_handoff = str(handoff)

    if agent == "manager":
        back = await daemon.call("resume", session=made["id"], prompt="go")
    else:
        back = await daemon.call("ensure_main", repo=str(repo))

    assert (back["id"], back["state"]) == (made["id"], "working")


@pytest.mark.asyncio
@pytest.mark.parametrize("shape", list(DAMAGED))
@pytest.mark.parametrize("entry", ["resume", "adopted_record", "adopt"])
async def test_others_are_refused_when_the_transcript_cant_tell(
    fake_adapter_daemon,
    repo: Path,
    short_tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
    entry: str,
    shape: str,
) -> None:
    daemon = fake_adapter_daemon
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(short_tmp))
    session_id = str(uuid.uuid4())
    write_lines(short_tmp, session_id, DAMAGED[shape])
    op, args = "resume", {"session": session_id, "prompt": "go"}
    if entry == "adopt":
        LiveEntry(short_tmp / "sessions", repo, UNUSED_INBOX, session_id=session_id).write()
        op, args = "adopt", {"claude_session_id": session_id}
    elif entry == "adopted_record":
        made = await daemon.call("create_manager", repo=str(repo), prompt="hi")
        await daemon.wait_for_state(made["id"], "idle")
        await daemon.call("stop", id=made["id"])
        record = daemon.manager.session(made["id"]).record
        record.claude_session_id, record.role = session_id, AgentRole.ADOPTED
        args["session"] = made["id"]

    with pytest.raises(DaemonRequestError) as refused:
        await daemon.call(op, **args)

    assert UNSURE in str(refused.value) and "answered a room" not in str(refused.value)


@pytest.mark.parametrize(
    ("text", "answer"),
    [
        (None, RoomAnswer.NOT_ROOM),  # No transcript: nothing to open.
        (PROMPT, RoomAnswer.NOT_ROOM),
        ("", RoomAnswer.CANT_TELL),
        (DAMAGED["nul_first"], RoomAnswer.CANT_TELL),
        (f"torn\n\n{ROOM_LINE}\n", RoomAnswer.ROOM),  # Skipped lines don't hide a room.
    ],
)
def test_what_a_transcript_says(tmp_path: Path, text: str | None, answer: RoomAnswer) -> None:
    session_id = str(uuid.uuid4())
    if text is not None:
        write_lines(tmp_path, session_id, text)
    assert room_answer(session_id, tmp_path / "projects") is answer
