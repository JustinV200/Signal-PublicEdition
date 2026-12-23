"""The owner's guards: unreadable ones stop a run before anything of it exists."""

import asyncio
from pathlib import Path

import pytest

from claude_sessions.ipc import DaemonRequestError

ROOM, MEMBER, RUN = "ab" * 32, "ef" * 32, "0f" * 16


@pytest.mark.asyncio
@pytest.mark.parametrize("op", ["room_request", "room_run_start"])
async def test_unreadable_guards_start_nothing(
    daemon, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, op: str
) -> None:
    config, state = tmp_path / "claude", tmp_path / "request-state"
    config.mkdir()
    (config / "settings.json").write_text("{ // a comment")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    monkeypatch.setenv("SESSIONS_STATE_DIR", str(state))
    args = {"room": ROOM, "from_member": MEMBER, "text": "help", "picks": ["Read"]}

    if op == "room_request":
        with pytest.raises(DaemonRequestError, match=r"settings\.json.*can't be read") as refused:
            await daemon.call(op, **args)
        words = str(refused.value)
    else:
        await daemon.call(op, run=RUN, lane="request", max_s=600, **args)
        result = {"state": "working"}
        async with asyncio.timeout(5):
            while result["state"] == "working":
                await asyncio.sleep(0.01)
                result = await daemon.call("room_run_result", run=RUN, room=ROOM)
        assert result["state"] == "failed"
        words = result["error"]

    assert "can't be read" in words
    assert str(config) not in words  # The words may reach other members.
    assert daemon.manager.all_sessions() == []
    assert not list(state.glob("room_requests/*"))
