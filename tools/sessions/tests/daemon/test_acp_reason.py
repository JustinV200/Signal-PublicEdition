"""The owner sees why an ACP agent went away, not the daemon's general "exited" words."""

from pathlib import Path

import pytest
from support.acp_harness import FakeProfile, do, only_new_processes

from claude_sessions.agents.acp import AcpAdapter

pytestmark = pytest.mark.asyncio


async def test_a_dead_acp_agents_own_reason_is_shown(
    tmp_path: Path, repo: Path, monkeypatch, daemon
):
    only_new_processes(monkeypatch)
    daemon.adapter = AcpAdapter(FakeProfile(tmp_path / "fake.log"))
    await daemon.crash_and_restart()  # A fresh manager on that adapter.
    manager = await daemon.call("create_manager", repo=str(repo), prompt=do([{"exit": 3}]))
    await daemon.until(lambda: not daemon.manager.session(manager["id"]).is_live)
    error = (await daemon.call("status", id=manager["id"]))["error"]
    assert "fake agent is dying" in error and "unexpectedly" not in error
