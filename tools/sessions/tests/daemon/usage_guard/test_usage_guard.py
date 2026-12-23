"""The usage guard: the usage tool's verdict through enforce_usage_guard and create_manager."""

import asyncio
import json
from pathlib import Path

import pytest
from support.agent_list import FakeAgentList, agent

from claude_sessions.agents.stub import StubAdapter
from claude_sessions.config import Settings
from claude_sessions.daemon.session import SessionError
from claude_sessions.daemon.usage_guard import UsageLimits, check_usage, enforce_usage_guard
from claude_sessions.ipc import DaemonRequestError

LIMITS = UsageLimits(five_hour_pct=90, weekly_pct=80)
PAUSE = json.dumps(
    {"verdict": "pause", "code": "unknown", "reason": "No fresh usage reading (last 3 h ago)."}
).encode()


@pytest.mark.asyncio
async def test_a_pause_refuses_and_warns_a_running_main(monkeypatch: pytest.MonkeyPatch) -> None:
    async def run(limits: UsageLimits) -> bytes:
        return PAUSE

    verdict = await check_usage(LIMITS, run)
    assert verdict.is_pause
    monkeypatch.setattr("claude_sessions.daemon.usage_guard.enforce.check_usage", _always(verdict))
    manager = FakeAgentList(agent("m-main", "main"))

    with pytest.raises(SessionError, match="No fresh usage reading"):
        await enforce_usage_guard(manager, Settings())

    [(to, note)] = manager.sent
    assert to == "m-main"
    assert "force=true" in note


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "output",
    [
        RuntimeError("exit 1"),
        OSError("no uv"),
        TimeoutError(),
        b"{not json",
        b"[]",
        b'{"verdict": "maybe", "code": "x", "reason": ""}',
    ],
)
async def test_an_unrunnable_usage_tool_fails_closed(output) -> None:
    async def run(limits: UsageLimits) -> bytes:
        if isinstance(output, Exception):
            raise output
        return output

    verdict = await check_usage(LIMITS, run)

    assert verdict.is_pause
    assert "force=true" in verdict.reason


@pytest.mark.asyncio
async def test_create_manager_pauses_with_the_tools_words_unless_forced(
    daemon, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_command(args: list[str], stdin: bytes, timeout_s: float) -> bytes:
        return PAUSE if args[0] == "check" else b""

    monkeypatch.setattr("claude_sessions.daemon.usage_guard.check.run_usage_command", fake_command)
    args = {"repo": str(repo), "prompt": "hi"}

    with pytest.raises(DaemonRequestError, match="No fresh usage reading"):
        await daemon.call("create_manager", **args)
    forced = await daemon.call("create_manager", force=True, **args)

    assert forced["role"] == "manager"


@pytest.mark.asyncio
@pytest.mark.parametrize("is_stub", [True, False])
async def test_only_a_stub_agent_starts_while_usage_is_unknown(
    daemon, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, is_stub: bool
) -> None:
    """A stub spends nothing; the real adapter (over a fake SDK) stays guarded on every path."""

    async def fake_command(args: list[str], stdin: bytes, timeout_s: float) -> bytes:
        return PAUSE if args[0] == "check" else b""

    monkeypatch.setattr("claude_sessions.daemon.usage_guard.check.run_usage_command", fake_command)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setenv("SESSIONS_STATE_DIR", str(tmp_path / "request-state"))
    if is_stub:
        daemon.adapter = StubAdapter()
        await daemon.crash_and_restart()
    room = {"room": "ab" * 32}
    member = {"from_member": "ef" * 32, "text": "help", "picks": ["Read"]}
    starts = {
        "create_manager": {"repo": str(tmp_path), "prompt": "hi"},
        "room_request": {**room, **member},
    }

    for op, args in starts.items():
        if is_stub:
            assert await daemon.call(op, **args)
        else:
            with pytest.raises(DaemonRequestError, match="Usage guard"):
                await daemon.call(op, **args)
    # A run answers its start at once and says on the next read why nothing was launched.
    run = {**room, "run": "0f" * 16}
    own = {"lane": "own", "text": "t", "mode": "secure", "folder": str(tmp_path), "max_s": 60}
    await daemon.call("room_run_start", **run, **own)
    async with asyncio.timeout(5):
        while (seen := await daemon.call("room_run_result", **run))["state"] == "working":
            await asyncio.sleep(0.01)

    assert seen["state"] == ("done" if is_stub else "paused")
    assert is_stub or "Usage guard" in seen["error"]
    assert is_stub or daemon.manager.all_sessions() == []


def _always(verdict):
    async def check(limits: UsageLimits):
        return verdict

    return check
