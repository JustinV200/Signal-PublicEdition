"""The daemon-start cleanup kills only what this state folder's non-Claude agents left."""

import asyncio
import dataclasses
import importlib
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from support.acp_harness import only_new_processes
from support.records import make_record

from claude_sessions.agents.stub import StubAdapter
from claude_sessions.config import Settings, agents_file
from claude_sessions.daemon.session import SessionStore
from claude_sessions.processes import RUN_MARKER_ENV

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _own_processes(monkeypatch):
    only_new_processes(monkeypatch)


def _marked(agent_id: str) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(120)"],
        env={**os.environ, RUN_MARKER_ENV: agent_id},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


async def test_start_kills_only_this_folders_agents(tmp_path: Path, monkeypatch):
    serving = importlib.import_module("claude_sessions.daemon.serve")
    local, claude, elsewhere = (f"s-u3a{uuid.uuid4().hex}" for _ in range(3))
    state = tmp_path / "state"
    records = [
        dataclasses.replace(make_record(1), id=local, model="local/m"),
        dataclasses.replace(make_record(2), id=claude, model="opus"),
    ]
    SessionStore(agents_file(state)).save(records)
    # No job object, and no background service: those reach the real repo and scheduler.
    monkeypatch.setattr(serving, "kill_children_with_daemon", lambda: None)
    monkeypatch.setattr(serving, "start_services", lambda bus, manager: [])
    settings = Settings(state_dir=state, daemon_port=0, hub_port=1)
    processes = [_marked(local), _marked(claude), _marked(elsewhere)]
    daemon = asyncio.create_task(serving.serve(settings, adapter=StubAdapter()))
    try:
        async with asyncio.timeout(30):
            while processes[0].poll() is None:
                assert not daemon.done(), daemon.exception()
                await asyncio.sleep(0.05)
        assert [p.poll() is None for p in processes[1:]] == [True, True]
    finally:
        daemon.cancel()
        await asyncio.wait({daemon})
        for process in processes:
            process.kill()
            process.wait()
