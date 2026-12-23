"""AutoCloser through a real daemon harness: closes keep the worktree and log an undoable entry."""

import json
from pathlib import Path

import pytest
from support.git_repos import isolate_git, make_repo

from claude_sessions.daemon.auto_close import AutoCloser

pytestmark = pytest.mark.asyncio

HOUR_S = 3600.0
THRESHOLD_S = 2 * HOUR_S


@pytest.fixture(autouse=True)
def _git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    isolate_git(monkeypatch, tmp_path)


class Fakes:
    """A settable clock plus fake brief functions that record what the closer asked for."""

    def __init__(self, waits: dict[str, int] | None) -> None:
        self.now = 1_000.0
        self.waits = waits
        self.logged: list[list[str]] = []

    def clock(self) -> float:
        return self.now

    async def read_waits(self) -> dict[str, int] | None:
        return self.waits

    async def run_brief(self, argv: list[str]) -> None:
        self.logged.append(argv)


async def _idle_manager(daemon, tmp_path: Path) -> dict:
    repo = make_repo(tmp_path, "Proj")
    agent = await daemon.call(
        "create_manager", repo=str(repo), prompt="hi", name="job", writes_code=True
    )
    await daemon.wait_for_state(agent["id"], "idle")
    return agent


def _closer(daemon, fakes: Fakes) -> AutoCloser:
    return AutoCloser(daemon.manager, fakes.clock, fakes.read_waits, fakes.run_brief)


async def test_inactive_manager_is_closed_after_the_threshold_with_worktree_kept(
    daemon, tmp_path: Path
) -> None:
    agent = await _idle_manager(daemon, tmp_path)
    fakes = Fakes({})
    closer = _closer(daemon, fakes)

    assert await closer.tick(THRESHOLD_S) == []
    fakes.now += THRESHOLD_S + 1
    assert await closer.tick(THRESHOLD_S) == [agent["id"]]

    assert [node["id"] for node in daemon.manager.tree()["managers"]] == []
    assert Path(agent["worktree"]).exists()
    assert len(fakes.logged) == 1
    argv = fakes.logged[0]
    assert argv[argv.index("log") + 1] == "decision"
    undo = json.loads(argv[argv.index("--undo") + 1])
    assert undo["tool"] == "mcp__sessions__resume_session"
    assert undo["args"]["claude_session_id"] == agent["claude_session_id"]
    fakes.now += THRESHOLD_S
    assert await closer.tick(THRESHOLD_S) == []
    assert len(fakes.logged) == 1


@pytest.mark.parametrize("is_unreadable", [True, False], ids=["unreadable", "open_wait"])
async def test_a_brief_that_is_unreadable_or_waiting_blocks_the_close(
    daemon, tmp_path: Path, is_unreadable: bool
) -> None:
    agent = await _idle_manager(daemon, tmp_path)
    fakes = Fakes(None if is_unreadable else {agent["id"]: 1})
    closer = _closer(daemon, fakes)
    await closer.tick(THRESHOLD_S)
    fakes.now += THRESHOLD_S + 1

    assert await closer.tick(THRESHOLD_S) == []

    assert len(daemon.manager.tree()["managers"]) == 1
    assert fakes.logged == []
