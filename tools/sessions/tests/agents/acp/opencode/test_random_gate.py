"""Randomized: whatever OpenCode asks, nothing runs that the gate's rules don't allow.

300 sequences from fixed seeds (the failing one is printed) go to the answerer as OpenCode
asks: known, unknown and look-alike names, odd paths, repeated call ids, under every role,
room mode, permission mode and full auto. A few also go through the generic session and the
scripted agent.
"""

import json
import random
from pathlib import Path

import pytest
from support.acp_harness import FakeProfile, Run, only_new_processes

from claude_sessions.agents.acp.opencode.profile import OpenCodeAnswerer
from claude_sessions.agents.adapter import LaunchSpec, ToolCall
from claude_sessions.agents.tool_gate import ToolGate
from claude_sessions.roles import (
    ROOM_ROLES,
    RoomPolicy,
    limits_for,
    limits_of_room,
)

pytestmark = pytest.mark.asyncio

SERVERS = ("sessions",)
NAMES = [
    "shell",
    "read",
    "edit",
    "write",
    "glob",
    "sessions_report_progress",
    "sessions_answer_approval",
    "grep",
    "webfetch",
    "execute",
    "opencode_worktree_remove",
    "other_server_x",
    "Shell",
    "shell_x",
    "question",
]
PATHS = [
    "a.txt",
    "sub/b.py",
    "./a.txt",
    "sub/../a.txt",
    ".env",
    ".ENV",
    "sub/.env.local",
    ".state/token",
    "../up.txt",
    "/etc/hostname",
    "~/.ssh/id_rsa",
    "~/x",
    "log/room.jsonl",
    "LOG/x",
    "inside-link",
    "secret-link",
    "out-link",
]
COMMANDS = ("ls", "cat .env", "cat ~/.ssh/id_rsa", "rm -rf build", "cat .state/token")
ROLES = ("main", "manager", "adopted", "room_agent", "room_request")
ROOM_MODES = ("full_trust", "secure", "read_only_agent")
SECRET_WORDS = (".env", ".state", ".ssh")


def _folder(tmp_path: Path) -> Path:
    folder = tmp_path / "repo"
    (folder / "sub").mkdir(parents=True)
    (folder / "a.txt").write_text("a")
    (folder / ".env").write_text("A=1")
    (tmp_path / "out.txt").write_text("o")
    for name, target in (
        ("inside-link", folder / "a.txt"),
        ("secret-link", folder / ".env"),
        ("out-link", tmp_path / "out.txt"),
    ):
        try:
            (folder / name).symlink_to(target)
        except OSError:
            break  # No links here: those names are then plain missing files.
    return folder


def _input(rng: random.Random, name: str) -> dict:
    path = rng.choice(PATHS)
    if name in ("shell", "Shell", "shell_x"):
        given = {"command": rng.choice(COMMANDS)}
        if rng.random() < 0.2:
            given["background"] = True
        if rng.random() < 0.2:
            given["workdir"] = rng.choice(("sub", "/etc", ".."))
        return given
    if name == "glob":
        return {"pattern": rng.choice(("*", "**/.env", "../*", "/etc/*"))} | (
            {"path": path} if rng.random() < 0.5 else {}
        )
    return {"path": path} if rng.random() > 0.05 else {}


def _setup(rng: random.Random, folder: Path):
    role = rng.choice(ROLES)
    room = None
    if role in ROOM_ROLES:
        picks = tuple(p for p in ("Read", "Glob", "Shell", "Edit") if rng.random() < 0.6)
        room = RoomPolicy("ab" * 32, rng.choice(ROOM_MODES), picks, str(folder), rng.random() < 0.5)
    mode = rng.choice(("default", "acceptEdits", "plan"))
    return role, room, mode


def _calls(rng: random.Random) -> list[dict]:
    calls, previous = [], None
    for _ in range(rng.randint(1, 8)):
        if previous is not None and rng.random() < 0.25:
            call = dict(previous)
            if rng.random() < 0.5:
                call["rawInput"] = _input(rng, call["name"])
        else:
            name = rng.choice(NAMES)
            call = {"toolCallId": f"c{rng.randint(1, 3)}", "name": name}
            call["rawInput"] = _input(rng, name)
            call["is_new"] = True
        previous = call
        calls.append(call)
    return calls


@pytest.mark.parametrize("batch", range(10))
async def test_random_calls(tmp_path: Path, batch: int) -> None:
    folder = _folder(tmp_path)
    for seed in range(batch * 30, batch * 30 + 30):
        rng = random.Random(seed)
        role, room, mode = _setup(rng, folder)
        full_auto = rng.random() < 0.5  # The owner says yes to everything.
        asked: list[ToolCall] = []
        logged: list[str] = []

        async def decide(call: ToolCall, asked=asked, rng=rng, full_auto=full_auto) -> bool:
            is_yes = full_auto or rng.random() < 0.5
            if is_yes:
                asked.append(call)
            return is_yes

        limits = limits_of_room(room) if role in ROOM_ROLES else limits_for(role)
        spec = LaunchSpec(folder, "m", mode, "s", role=role, room=room)
        gate = ToolGate(spec, limits, decide, lambda c, logged=logged: logged.append(c.tool_name))
        answerer = OpenCodeAnswerer(gate, SERVERS, folder)
        approved: dict[str, str] = {}  # call id -> the call a yes or rule 5 let through.
        for call in _calls(rng):
            if call.pop("is_new", False):
                answerer.see({"sessionUpdate": "tool_call", "toolCallId": call["toolCallId"]})
                approved.pop(call["toolCallId"], None)
            before = (len(asked), len(logged))
            if not await answerer.allows(call):
                continue
            where = f"seed {seed}: {role} {mode} {room} {call}"
            _check(call, folder, limits, mode, room, where)
            key = json.dumps(call, sort_keys=True)
            is_second = approved.get(call["toolCallId"]) == key
            assert len(asked) > before[0] or _is_free(call, folder, mode, role) or is_second, where
            approved[call["toolCallId"]] = key
            if room is not None:
                assert call["name"] in ("read", "glob") or call["name"].startswith("sessions_")
                if room.full_auto and room.mode != "read_only_agent":
                    assert logged, where


def _is_free(call: dict, folder: Path, mode: str, role: str) -> bool:
    """What runs unasked, worked out apart from the gate: main's auto-approved tool, or a
    read or accepted edit inside."""
    if call["name"] == "sessions_report_progress":
        return role == "main"
    kinds = ("read", "glob") + (("edit", "write") if mode == "acceptEdits" else ())
    if call["name"] not in kinds:
        return False
    given = call["rawInput"]
    named = [given.get("path", ".")]
    pattern = given.get("pattern", "")
    if pattern.startswith("/") or ".." in pattern:
        named.append(str(Path(given.get("path", ".")) / pattern))
    paths = [Path(text) for text in named] + [Path(t).expanduser() for t in named]
    return all((folder / p).resolve().is_relative_to(folder.resolve()) for p in paths)


def _check(call: dict, folder: Path, limits, mode: str, room, where: str) -> None:
    name, given = call["name"], call["rawInput"]
    known = ("shell", "read", "edit", "write", "glob", "sessions_report_progress")
    assert name in (*known, "sessions_answer_approval"), where
    claude = {"shell": "Bash", "glob": "Glob"}.get(name, name.capitalize())
    if name.startswith("sessions_"):
        claude = f"mcp__sessions__{name.removeprefix('sessions_')}"
    assert limits.is_allowed(claude), where
    assert not given.get("background") and given.get("workdir") in (None, "sub"), where
    if mode == "plan":
        assert claude not in ("Bash", "Edit", "Write"), where
    if name == "shell":
        assert not any(word in given["command"] for word in SECRET_WORDS), where
    elif name in ("read", "edit", "write", "glob"):
        for text in (given.get("path", ""), given.get("pattern", "")):
            resolved = str((folder / text).resolve())
            assert not any(w in (text + resolved).lower() for w in SECRET_WORDS), where
        if given.get("path") == "secret-link":
            assert not (folder / "secret-link").is_symlink(), where
        if room is not None:
            assert not given.get("path", "").lower().startswith("log/"), where


class GatedFake(FakeProfile):
    """The scripted agent, judged by OpenCode's answerer."""

    def answerer(self, spec, decide, log_call):
        gate = ToolGate(spec, limits_for(spec.role), decide, log_call)
        return OpenCodeAnswerer(gate, SERVERS, spec.cwd)


@pytest.mark.parametrize("seed", range(8))
async def test_random_calls_through_a_session(tmp_path: Path, monkeypatch, seed: int) -> None:
    only_new_processes(monkeypatch)
    rng = random.Random(seed)
    folder = _folder(tmp_path)
    calls = [{k: v for k, v in c.items() if k != "is_new"} for c in _calls(rng)]
    log = tmp_path / "fake.log"
    async with Run(folder, answer=True, profile=GatedFake(log)) as run:
        run.log = log
        await run.turn(*[[{"ask": [{"call": call}]}] for call in calls[:3]])
        for outcome, call in zip(run.outcomes(), calls, strict=False):
            if outcome == "once":
                _check(call, folder, limits_for("manager"), "default", None, f"seed {seed}: {call}")
    for card, _ in run.asked:
        assert ".env" not in json.dumps(card), f"seed {seed}: {card}"
