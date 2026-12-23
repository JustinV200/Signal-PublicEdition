"""Closing a manager from Home: remove_agent(keep_worktree) and the remove_check preview."""

from pathlib import Path

import pytest
from support.git_repos import commit_file, git, isolate_git, make_repo

from claude_sessions.daemon.tree import REGISTRY
from claude_sessions.ipc import DaemonRequestError

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    isolate_git(monkeypatch, tmp_path)


async def code_manager(daemon, tmp_path: Path) -> dict:
    repo = make_repo(tmp_path, "Proj")
    args = {"repo": str(repo), "prompt": "hi", "name": "job", "writes_code": True}
    agent = await daemon.call("create_manager", **args)
    await daemon.wait_for_state(agent["id"], "idle")
    return agent


async def test_remove_with_keep_worktree_stops_cli_forgets_subagents_and_waits_keeps_worktree(
    daemon, tmp_path: Path
) -> None:
    agent = await code_manager(daemon, tmp_path)
    started = {"type": "tool_use", "agent": agent["id"], "name": "Agent", "tool_use_id": "toolu_1"}
    REGISTRY.apply({**started, "input": {"description": "dig"}})
    await daemon.call("add_wait", agent=agent["id"], what="CI", in_minutes=5)
    client = daemon.factory.clients[-1]

    removed = await daemon.call("remove_agent", id=agent["id"], keep_worktree=True)

    assert client.is_disconnected
    assert removed["waits_cancelled"] == 1
    assert removed["worktree"]["removed"] is False
    assert (await daemon.call("tree"))["managers"] == []
    assert agent["id"] not in REGISTRY._entries  # The tree read dropped its subagents.
    assert Path(agent["worktree"]).exists()
    assert git(Path(agent["worktree"]), "branch", "--show-current") == agent["branch"]


async def test_remove_check_reports_dirty_and_unlanded_commits(daemon, tmp_path: Path) -> None:
    agent = await code_manager(daemon, tmp_path)
    worktree = Path(agent["worktree"])
    commit_file(worktree, "work.txt", "done\n")
    (worktree / "scratch.txt").write_text("wip\n", encoding="utf-8")

    check = await daemon.call("remove_check", id=agent["id"])

    assert (check["uncommitted"], check["unlanded_commits"], check["branch"]) == (
        True,
        1,
        agent["branch"],
    )
    assert check["has_worktree"] is True
    assert "worktree" not in check  # No paths in the reply.
    main = await daemon.call("ensure_main", repo=str(tmp_path / "Proj"))
    with pytest.raises(DaemonRequestError, match="can't be removed"):
        await daemon.call("remove_check", id=main["id"])
