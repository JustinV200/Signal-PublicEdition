"""A rooms tool that reads a room, or a skill imported from one, marks the agent that calls or
loads it, without anyone saying so."""

import os
from pathlib import Path

import pytest
from support.fakes import fake_reply
from support.marked import OTHER_ROOM, ROOM, mark_of, start_main, start_manager

from claude_sessions.agents import SubagentEvent, ToolUse
from claude_sessions.daemon.room_mark import MARKER
from claude_sessions.ipc import DaemonRequestError

pytestmark = pytest.mark.asyncio


def _skill(skills: Path, name: str, marker: str | None) -> Path:
    folder = skills / name
    (folder / "sub").mkdir(parents=True)
    (folder / "SKILL.md").write_text("do things", encoding="utf-8")
    if marker is not None:
        (folder / MARKER).write_text(marker, encoding="ascii")
    return folder


@pytest.fixture
def skills(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    root = tmp_path / "claude" / "skills"
    _skill(root, "roomy", ROOM + "\n")
    _skill(root, "damaged", "junk")
    _skill(root, "plain", None)
    # A marked folder outside the skills folder: a copy brings its marker along.
    _skill(tmp_path, "copied", ROOM)
    # A marker nested inside it can't choose the room shown.
    nested = _skill(tmp_path / "copied", "inner", OTHER_ROOM)
    (nested / "notes.md").write_text("more", encoding="utf-8")
    return root


def _calling(call: ToolUse | SubagentEvent):
    """A fake agent that makes this tool call on its next prompt."""
    return lambda prompt, session_id: [call, *fake_reply(prompt, session_id)]


def _skill_call(name: str) -> ToolUse:
    return ToolUse("tu1", "Skill", {"skill": name})


def _read(path: Path) -> ToolUse:
    return _read_as(str(path))


def _read_as(file_path: str) -> ToolUse:
    return ToolUse("tu1", "Read", {"file_path": file_path})


def _posix(path: Path) -> str:
    """Git Bash's spelling on Windows (C:/x as /c/x); elsewhere the path itself."""
    return f"/{path.drive[0].lower()}{path.as_posix()[2:]}" if path.drive else str(path)


@pytest.mark.parametrize(
    ("how", "expected"),
    [
        ("skill", ROOM),
        ("subagent", ROOM),
        ("read", ROOM),
        ("read copy", ROOM),
        ("read nested", ROOM),
        ("read home", ROOM),
        ("read relative", ROOM),
        ("read posix drive", ROOM),
        ("read long prefix", ROOM),
        ("damaged", None),
        ("send /name", ROOM),
        ("create /name", ROOM),
        ("plain skill", "unmarked"),
        ("read elsewhere", "unmarked"),
        ("framed request", "unmarked"),
        ("room read", ROOM),
        ("member agent", ROOM),
        ("room not said", None),
        ("room list", "unmarked"),
    ],
)
async def test_loading_a_room_skill_marks_the_agent_that_loads_it(
    fake_adapter_daemon,
    repo: Path,
    tmp_path: Path,
    skills: Path,
    how: str,
    expected: str | None,
    monkeypatch,
) -> None:
    daemon = fake_adapter_daemon
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path))
    calls = {
        "skill": _skill_call("/roomy"),
        "subagent": SubagentEvent("tu0", _skill_call("roomy")),
        "read": _read(skills / "roomy" / "SKILL.md"),
        "read copy": _read(tmp_path / "copied" / "sub" / "notes.md"),
        "read nested": _read(tmp_path / "copied" / "inner" / "notes.md"),
        # The other ways the Read tool takes a path to the same file.
        "read home": _read_as("~/copied/SKILL.md"),
        "read relative": _read_as(os.path.relpath(tmp_path / "copied" / "SKILL.md", repo)),
        "read posix drive": _read_as(_posix(tmp_path / "copied" / "SKILL.md")),
        "read long prefix": _read_as(f"\\\\?\\{tmp_path / 'copied' / 'SKILL.md'}"),
        "damaged": _skill_call("damaged"),
        "plain skill": _skill_call("plain"),
        "read elsewhere": _read(skills / "plain" / "SKILL.md"),
        "room read": ToolUse("tu1", "mcp__rooms__room_read", {"room": ROOM}),
        "member agent": ToolUse("tu1", "mcp__rooms__ask_member_agent", {"room": ROOM}),
        "room not said": ToolUse("tu1", "mcp__rooms__room_read", {}),
        "room list": ToolUse("tu1", "mcp__rooms__room_list", {}),
    }
    if how == "framed request":
        frame = "Framed skill request.\nskill: roomy"
        assert await mark_of(daemon, await start_main(daemon, repo, prompt=frame)) is None
        return
    if how == "create /name":
        agent_id = await start_manager(daemon, repo, prompt="/roomy now")
    else:
        if how in calls:
            daemon.adapter.reply = _calling(calls[how])
        agent_id = await start_manager(daemon, repo)
        if how == "send /name":
            await daemon.call("send", id=agent_id, prompt="/roomy now")

    mark = await mark_of(daemon, agent_id)
    if expected == "unmarked":
        assert mark is None
    else:
        assert (mark["cause"], mark["room"]) == ("room_text", expected)


async def test_owner_start_refuses_a_room_skill(
    fake_adapter_daemon, repo: Path, skills: Path
) -> None:
    daemon = fake_adapter_daemon
    with pytest.raises(DaemonRequestError, match="skill came from a room"):
        await daemon.call("owner_start", request="a" * 32, repo=str(repo), prompt="/roomy")
    assert daemon.window.shown == []
