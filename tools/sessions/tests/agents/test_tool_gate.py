"""ToolGate: the order of its checks, and that any doubt refuses."""

import os
import shutil
import sys
from pathlib import Path

import pytest

from claude_sessions.agents.adapter import LaunchSpec, PrivateSpec, ToolCall
from claude_sessions.agents.tool_gate import ToolGate
from claude_sessions.read_only import ListedCommands
from claude_sessions.roles import RoomPolicy, limits_for, limits_of_room, private_limits

pytestmark = pytest.mark.asyncio


class Gate:
    """A ToolGate with a recording owner who says yes, and a recording room log."""

    def __init__(self, folder: Path, role: str = "manager", mode: str = "default", room=None):
        self.asked: list[ToolCall] = []
        self.logged: list[str] = []
        spec = LaunchSpec(folder, "m", mode, "s", role=role, room=room)
        limits = limits_of_room(room) if room is not None else limits_for(role)
        self.gate = ToolGate(spec, limits, self._decide, lambda c: self.logged.append(c.tool_name))

    async def _decide(self, call: ToolCall) -> bool:
        self.asked.append(call)
        return True

    async def allows(self, name: str, path: str | None = None, **tool_input) -> bool:
        if path is not None and name in ("Read", "Edit", "Write"):
            tool_input["file_path"] = path
        paths = () if path is None else (Path(path),)
        return await self.gate.allows(ToolCall(name, tool_input, None), paths)


def _room(folder: Path, full_auto: bool = True) -> RoomPolicy:
    return RoomPolicy("ab" * 32, "full_trust", ("Read", "Shell"), str(folder), full_auto)


@pytest.mark.parametrize(
    ("role", "tool"),
    [("main", "Bash"), ("main", "Edit"), ("manager", "mcp__sessions__answer_approval")],
)
async def test_role_limits_beat_full_auto(tmp_path: Path, role: str, tool: str) -> None:
    gate = Gate(tmp_path, role)
    assert not await gate.allows(tool, command="ls")
    assert gate.asked == []


async def test_auto_approved_tools_run_without_a_card(tmp_path: Path) -> None:
    main = Gate(tmp_path, "main")
    for tool in ("mcp__sessions__report_progress", "mcp__brief__brief_get"):
        assert await main.allows(tool, text="x")
    assert main.asked == []
    # Off the list, or on the ask list too (mcp__scheduler allows, schedule_delete asks).
    for tool in ("mcp__sessions__start_session", "mcp__scheduler__schedule_delete"):
        assert await main.allows(tool, text="x")
    assert [c.tool_name for c in main.asked] == [
        "mcp__sessions__start_session",
        "mcp__scheduler__schedule_delete",
    ]


async def test_order_of_modes(tmp_path: Path) -> None:
    plain = Gate(tmp_path)
    assert await plain.allows("Read", "a.txt") and plain.asked == []
    assert await plain.allows("Edit", "a.txt") and len(plain.asked) == 1
    assert await plain.allows("Read", "/etc/hostname") and len(plain.asked) == 2
    accepting = Gate(tmp_path, mode="acceptEdits")
    assert await accepting.allows("Write", "a.txt") and accepting.asked == []
    planning = Gate(tmp_path, mode="plan")
    for tool in ("Edit", "Write", "Bash"):
        assert not await planning.allows(tool, "a.txt", command="ls")
    assert planning.asked == []


async def test_secrets_refused_before_the_owner(tmp_path: Path) -> None:
    gate = Gate(tmp_path, mode="acceptEdits")
    assert not await gate.allows("Read", ".env")
    assert not await gate.allows("Edit", ".env")
    assert not await gate.allows("Bash", command="cat .env")
    assert not await gate.allows("Glob", ".", pattern="**/.env*")
    assert gate.asked == []


async def test_card_names_where_a_link_leads(tmp_path: Path) -> None:
    folder, outside = tmp_path / "repo", tmp_path / "outside.txt"
    folder.mkdir()
    outside.write_text("x")
    try:
        (folder / "in.txt").symlink_to(outside)
    except OSError:
        pytest.skip("no links here")
    gate = Gate(folder)
    assert await gate.allows("Read", "in.txt")
    assert gate.asked[0].tool_input["file_path"] == str(outside.resolve())


async def test_room_reads_are_logged(tmp_path: Path) -> None:
    gate = Gate(tmp_path, "room_agent", room=_room(tmp_path))
    assert await gate.allows("Read", "a.txt")
    assert gate.logged == ["Read"]
    assert not await gate.allows("Bash", command="ls")  # A room role gets no shell here.
    gate.gate._log_call = None
    assert not await gate.allows("Read", "a.txt")


@pytest.mark.parametrize("path", ["log/room.jsonl", "LOG/x", "../x", "/etc/hostname"])
async def test_room_log_folder_refused(tmp_path: Path, path: str) -> None:
    gate = Gate(tmp_path, "room_agent", room=_room(tmp_path))
    assert not await gate.allows("Read", path)
    assert gate.logged == [] and gate.asked == []


async def test_error_refuses(tmp_path: Path) -> None:
    async def broken(call: ToolCall) -> bool:
        raise RuntimeError("no owner")

    spec = LaunchSpec(tmp_path, "m", "default", "s", role="manager")
    gate = ToolGate(spec, limits_for("manager"), broken, None)
    assert not await gate.allows(ToolCall("Bash", {"command": "ls"}, None), ())


@pytest.mark.asyncio
async def test_only_its_own_saved_output_is_readable(tmp_path: Path) -> None:
    repo, agents = tmp_path / "repo", tmp_path / ".state" / "local-agents"
    mine, other = (agents / name / "data/opencode/shell" for name in ("a1", "a2"))
    for folder in (repo, mine / "x", other / "x"):
        folder.mkdir(parents=True)
    for folder in (mine, other):
        (folder / "x" / "sh_1.out").write_text("output")
    (mine / "x" / "notes.txt").write_text("no")
    secret = tmp_path / ".state" / "daemon-token"
    secret.write_text("t")
    os.link(secret, mine / "x" / "hard.out")
    asked: list[ToolCall] = []

    async def decide(call: ToolCall) -> bool:
        asked.append(call)
        return True

    spec = LaunchSpec(
        cwd=repo, model="m", permission_mode="default", session_id="s", role="manager"
    )
    gate = ToolGate(spec, limits_for("manager"), decide, None, mine.resolve())

    async def read(path: Path, name: str = "Read") -> bool:
        return await gate.allows(ToolCall(name, {"file_path": str(path)}, None), (path,))

    assert await read(mine / "x" / "sh_1.out")
    for path in (
        other / "x" / "sh_1.out",
        mine / "x" / "notes.txt",
        mine / "x" / "hard.out",
        secret,
    ):
        assert not await read(path), path
    assert not await read(mine / "x" / "sh_1.out", "Edit")
    assert asked == []
    # The folder swapped for a link to another agent's: nothing in it counts.
    if sys.platform != "win32":
        shutil.rmtree(mine)
        mine.symlink_to(other, target_is_directory=True)
        assert not await read(mine / "x" / "sh_1.out")


@pytest.mark.parametrize(
    "path",
    [
        ".git/hooks/pre-commit",
        ".claude/settings.json",
        ".mcp.json",
        "opencode.json",
        "sub/AGENTS.md",
        "claude.md",
        ".bashrc",
        "a/../.git/config",
    ],
)
async def test_settings_files_ask_even_in_accept_edits(tmp_path: Path, path: str) -> None:
    gate = Gate(tmp_path, mode="acceptEdits")
    assert await gate.allows("Write", path) and len(gate.asked) == 1


async def test_a_repo_under_dot_claude_still_accepts_edits(tmp_path: Path) -> None:
    repo = tmp_path / ".claude" / "worktrees" / "w"
    repo.mkdir(parents=True)
    gate = Gate(repo, mode="acceptEdits")
    assert await gate.allows("Edit", "src/a.py") and gate.asked == []


async def test_only_the_private_job_itself_reaches_its_worktree(tmp_path: Path) -> None:
    private = tmp_path / ".signal-worktrees" / "proj" / "private-s-0123abcd"
    ordinary = Gate(tmp_path)
    assert not await ordinary.allows("Read", str(private / "notes.txt"))
    assert not await ordinary.allows("Bash", command=f"cat {private}/notes.txt")
    assert not await ordinary.allows("Glob", pattern="../*/private-s-*/**")
    assert ordinary.asked == []


@pytest.mark.skipif(sys.platform == "win32", reason="local agents are Linux only")
@pytest.mark.parametrize("mode", ["default", "plan"])
async def test_a_private_job_without_the_shell_may_still_read(tmp_path: Path, mode: str) -> None:
    asked: list[ToolCall] = []

    async def decide(call: ToolCall) -> bool:
        asked.append(call)
        return True

    (tmp_path / "a.txt").write_text("a")
    private = PrivateSpec((), tmp_path)
    spec = LaunchSpec(tmp_path, "m", mode, "s", role="manager", private=private)
    gate = ToolGate(spec, private_limits(()), decide, None, None, ListedCommands())

    async def runs(command: str, title: str | None = None) -> bool:
        return await gate.allows(ToolCall("Bash", {"command": command}, title), ())

    assert await runs("cat a.txt")
    assert not await runs("cat a.txt", "Run a command in sub")  # Its paths start elsewhere.
    for command in ("curl https://example.invalid", "cat a.txt; id", "cat .env"):
        assert not await runs(command), command
    main = ToolGate(
        LaunchSpec(tmp_path, "m", mode, "s", role="main"),
        *(limits_for("main"), decide, None, None, ListedCommands()),
    )
    assert not await main.allows(ToolCall("Bash", {"command": "ls"}, None), ())
    assert asked == []
