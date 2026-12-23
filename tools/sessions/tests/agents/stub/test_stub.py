"""The stub agent: a deterministic reply reporting the mode's limits, and the real-state refusal."""

import json
from pathlib import Path

import pytest

from claude_sessions.agents import LaunchSpec, ToolUse
from claude_sessions.agents.stub import STUB_ENV, StubAdapter, StubRefusedError, stub_requested
from claude_sessions.config.paths import DEFAULT_DAEMON_PORT, DEFAULT_STATE_DIR
from claude_sessions.roles import RoomPolicy

ROOM = "ab" * 32


async def _reply(spec: LaunchSpec, prompt: str) -> tuple[list, str]:
    """Run one stub turn; the events up to the turn end, and the reply text."""
    session = StubAdapter().open(spec, None, None)
    await session.start()
    await session.send(prompt)
    events = []
    async for event in session.events():
        events.append(event)
        if type(event).__name__ == "TurnEnded":
            break
    return events, events[-1].final_text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("mode", "picks", "verdicts"),
    [
        (
            "read_only_agent",
            ("Write",),
            "Read: allowed, Write: refused, Shell: refused, Agent: refused",
        ),
        (
            "secure",
            ("Read", "Write"),
            "Read: allowed, Write: allowed, Shell: refused, Agent: refused",
        ),
    ],
)
async def test_stub_reply_reports_mode_limits(tmp_path: Path, mode, picks, verdicts) -> None:
    policy = RoomPolicy(ROOM, mode, picks, str(tmp_path))
    spec = LaunchSpec(tmp_path, None, "default", session_id="s", role="room_agent", room=policy)
    events, text = await _reply(spec, "first line\n\nask me\n")
    assert text == f"stub agent (mode {mode})\n{verdicts}\nlast line: ask me"
    tool_use = next(event for event in events if isinstance(event, ToolUse))
    assert tool_use.name == "Read" and tool_use.input["file_path"] == str(tmp_path / "chat.md")
    assert (await _reply(spec, "first line\n\nask me\n"))[1] == text  # Deterministic.


@pytest.mark.asyncio
async def test_read_only_request_lists_what_it_can_read(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("print(1)\nprint(2)\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("hello\n", encoding="utf-8")
    policy = RoomPolicy(ROOM, "read_only_agent", (), str(tmp_path))
    spec = LaunchSpec(tmp_path, None, "default", session_id="s", role="room_request", room=policy)
    _, text = await _reply(spec, "ask\n")
    assert text.splitlines()[3:] == [
        "files: README.md, src/app.py",
        "first line of README.md: hello",
    ]


@pytest.mark.asyncio
async def test_only_the_ask_itself_scripts_the_reply(tmp_path: Path) -> None:
    """An earlier scripted ask stays in the history a later run is shown."""
    policy = RoomPolicy(ROOM, "read_only_agent", (), str(tmp_path))
    spec = LaunchSpec(tmp_path, None, "default", session_id="s", role="room_agent", room=policy)
    history = [{"kind": "ask", "text": "stub say: old"}]
    for ask, expected in (("stub say: new", "new"), ("read only now", "stub agent")):
        body = json.dumps({"ask": {"from": "A", "text": ask}, "agent_thread": history})
        assert (await _reply(spec, f"line\n{body}"))[1].startswith(expected)


@pytest.mark.parametrize(
    ("environ", "state_dir", "port", "expected"),
    [
        ({}, DEFAULT_STATE_DIR, None, False),
        ({STUB_ENV: "0"}, DEFAULT_STATE_DIR, None, False),
        ({STUB_ENV: "1"}, Path("isolated-state"), 47911, True),
        ({STUB_ENV: "1"}, DEFAULT_STATE_DIR, 47911, StubRefusedError),
        ({STUB_ENV: "1"}, DEFAULT_STATE_DIR / ".." / ".state", 47911, StubRefusedError),
        ({STUB_ENV: "yes"}, Path("isolated-state"), 47911, StubRefusedError),
        # The real daemon's port is refused even on an isolated state folder.
        ({STUB_ENV: "1"}, Path("isolated-state"), DEFAULT_DAEMON_PORT, StubRefusedError),
    ],
)
def test_stub_refused_on_real_state_dir(environ, state_dir, port, expected) -> None:
    if expected is StubRefusedError:
        with pytest.raises(StubRefusedError):
            stub_requested(environ, state_dir, port)
    else:
        assert stub_requested(environ, state_dir, port) is expected
