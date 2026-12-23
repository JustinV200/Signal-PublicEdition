"""A private job on the real OpenCode against the stand-in server: its text is written to its
own data folder and its record and nowhere else, and removing it leaves none of it.

Skipped without `opencode`. Run without network:
unshare -rn sh -c "ip link set lo up && pytest tests/daemon/private/test_private_files.py"
"""

import asyncio
import json
import logging
import os
import shutil
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest
import pytest_asyncio
from daemon.conftest import DaemonHarness
from support.acp_harness import only_new_processes
from support.fakes import FakeAdapter
from support.local_kinds import LmStudio
from support.openai_server import Call, StandIn
from support.private_jobs import CANARY, PROMPT, job_args, use_local

from claude_sessions.agents import RoutingAdapter
from claude_sessions.agents.acp import AcpAdapter
from claude_sessions.agents.acp.opencode import OpenCodeProfile
from claude_sessions.models import Source

OPENCODE = shutil.which("opencode")
pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(OPENCODE is None or sys.platform == "win32", reason="needs opencode"),
]
WAIT_S = 90.0
# Long enough that OpenCode saves the output to a file, and a temporary file of its own.
COMMAND = f'echo {CANARY} > "$TMPDIR/scratch"; for i in $(seq 1 9000); do echo {CANARY}; done'
AGAIN = f"and say {CANARY} again"
# The headings OpenCode's compaction checks its summary for.
SUMMARY = f"## Objective\n- {CANARY}\n## Requirements\n-\n## Decisions\n-\n## Work State\n- ok"


class Model(StandIn):
    """The stand-in, able to answer OpenCode's request for a compaction summary."""

    def turn(self, body: dict) -> str | Call:
        last = json.dumps((body.get("messages") or [{}])[-1])
        return SUMMARY if "structured summary" in last else super().turn(body)


def _holders(roots: list[Path], since: float) -> list[Path]:
    """Files written since `since` whose name or bytes hold the canary."""
    found = []
    for root in roots:
        for folder, _, names in os.walk(root):
            for name in names:
                path = Path(folder, name)
                try:
                    if path.is_symlink() or not path.is_file() or path.stat().st_mtime < since:
                        continue
                    if CANARY in name or CANARY.encode() in path.read_bytes():
                        found.append(path)
                except OSError:
                    continue  # Gone meanwhile, or another user's.
    return found


def _ours(found: list[Path], tmp_path: Path) -> list[Path]:
    """Without other tests' folders: their private jobs carry the same canary."""
    every = tmp_path.parent.parent  # pytest's folder for all runs.
    return [p for p in found if p.is_relative_to(tmp_path) or not p.is_relative_to(every)]


async def _until(is_done: Callable[[], bool]) -> None:
    deadline = time.monotonic() + WAIT_S
    while not is_done():
        assert time.monotonic() < deadline, "timed out waiting for OpenCode"
        await asyncio.sleep(0.1)


@pytest.fixture
def server(model_settings: Path):
    loaded = {"state": "loaded", "loaded_context_length": 32768}
    script = {PROMPT: Call("shell", {"command": COMMAND}), AGAIN: f"{CANARY} it is"}
    with Model(["stand-in"], script, LmStudio({"stand-in": loaded})) as stand_in:
        use_local(model_settings, stand_in.url)
        yield stand_in


@pytest_asyncio.fixture
async def real_daemon(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    for name in ("XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_CONFIG_HOME"):
        monkeypatch.delenv(name, raising=False)
    only_new_processes(monkeypatch)
    state = tmp_path / ".state"
    local = AcpAdapter(OpenCodeProfile(state, OPENCODE))
    adapter = RoutingAdapter({Source.CLAUDE: FakeAdapter(), Source.LOCAL: local})
    harness = DaemonHarness(state, repo_root=tmp_path, adapter=adapter)
    await harness.start()
    yield harness
    await harness.close()


async def test_its_text_stays_in_its_own_folder_and_goes_with_it(
    real_daemon, server, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    daemon, since = real_daemon, time.time() - 1
    # tmp_path is under the temporary folder; the others catch what ignores TMPDIR.
    places = [tmp_path, Path("/tmp"), Path("/var/tmp"), Path("/dev/shm")]
    if runtime := os.environ.get("XDG_RUNTIME_DIR"):
        places.append(Path(runtime))
    await daemon.run_context()
    job = await daemon.call("private_start", **job_args(tmp_path, allow=["shell"]))
    agent_id, folder = job["id"], daemon.state_dir / "private" / job["id"]
    session = daemon.manager.session(agent_id)

    def answered(turns: int) -> Callable[[], bool]:
        def done() -> bool:
            chats = [body for path, body in server.requests if path == "/v1/chat/completions"]
            return len(chats) >= turns and session.record.state == "idle"

        return done

    await _until(answered(2))  # The command and what followed it.
    assert (folder / "tmp" / "scratch").read_text().strip() == CANARY  # The command ran.
    await daemon.call("send", id=agent_id, prompt=AGAIN)
    await _until(answered(3))
    await daemon.call("compact", id=agent_id)
    await _until(answered(4))

    allowed = (folder, daemon.private_file)
    held = _ours(_holders(places, since), tmp_path)
    assert any(path.is_relative_to(folder) for path in held)  # So the search can find it.
    assert [p for p in held if not any(p.is_relative_to(a) for a in allowed)] == []
    assert CANARY not in caplog.text
    assert CANARY not in " ".join(await daemon.drain_notes())

    await daemon.call("remove_agent", id=agent_id)

    assert not folder.exists()
    assert _ours(_holders(places, since), tmp_path) == []
    assert CANARY not in caplog.text
