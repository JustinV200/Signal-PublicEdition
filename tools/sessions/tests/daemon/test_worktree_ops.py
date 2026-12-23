"""create_manager with writes_code and remove_agent, through the daemon: worktree per manager."""

import os
import shutil
import sys
from pathlib import Path

import pytest
from support.git_repos import commit_file, git, isolate_git, make_repo

from claude_sessions.ipc import DaemonRequestError
from claude_sessions.repos import worktrees

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    isolate_git(monkeypatch, tmp_path)


async def test_two_managers_get_separate_worktrees_and_remove_deletes_one(
    daemon, tmp_path: Path
) -> None:
    repo = make_repo(tmp_path, "Proj")
    args = {"repo": str(repo), "prompt": "hi", "name": "job", "writes_code": True}
    first = await daemon.call("create_manager", **args)
    second = await daemon.call("create_manager", **args)

    assert first["worktree"] != second["worktree"]
    assert first["branch"] != second["branch"]
    for agent in (first, second):
        # The CLI runs in the worktree, which is on the agent's own branch.
        assert agent["repo_path"] == agent["worktree"]
        assert git(Path(agent["worktree"]), "branch", "--show-current") == agent["branch"]

    await daemon.wait_for_state(first["id"], "idle")
    removed = await daemon.call("remove_agent", id=first["id"])

    assert removed["worktree"]["removed"] is True
    assert not Path(first["worktree"]).exists()
    assert Path(second["worktree"]).exists()


async def test_cwd_moves_into_the_worktree_and_must_be_inside_the_repo(
    daemon, tmp_path: Path
) -> None:
    repo = make_repo(tmp_path, "Proj")
    (repo / "web").mkdir()
    commit_file(repo, "web/app.txt", "app\n")
    args = {"repo": str(repo), "prompt": "hi", "writes_code": True}

    agent = await daemon.call("create_manager", cwd=str(repo / "web"), **args)

    # The same subfolder, but in the worktree: the main checkout is never edited.
    assert Path(agent["repo_path"]) == Path(agent["worktree"]) / "web"
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    with pytest.raises(DaemonRequestError, match="must be inside the repo"):
        await daemon.call("create_manager", cwd=str(outside), **args)


async def test_cwd_linked_outside_the_worktree_is_refused(
    daemon, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path, "Proj")
    (repo / "web").mkdir()
    commit_file(repo, "web/app.txt", "app\n")
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    real_create = worktrees.create_worktree

    def create_then_link_web(*args, **kwargs):
        # Stands in for a committed symlink: the worktree's web/ now points elsewhere.
        worktree = real_create(*args, **kwargs)
        web = worktree.path / "web"
        shutil.rmtree(web)
        if sys.platform == "win32":
            import _winapi

            _winapi.CreateJunction(str(outside), str(web))  # needs no privilege
        else:
            os.symlink(outside, web)
        return worktree

    # The handler imports create_worktree at call time, so patching the module is enough.
    monkeypatch.setattr(worktrees, "create_worktree", create_then_link_web)
    with pytest.raises(DaemonRequestError, match="resolves outside the worktree"):
        await daemon.call(
            "create_manager", repo=str(repo), prompt="hi", cwd=str(repo / "web"), writes_code=True
        )


@pytest.mark.parametrize(("extra", "refusal"), [({}, None), ({"writes_code": True}, "worktree")])
async def test_life_kind_runs_in_the_main_checkouts_life_folder(
    daemon, tmp_path: Path, extra: dict, refusal: str | None
) -> None:
    repo = make_repo(tmp_path, "Proj")
    (repo / "life").mkdir()
    commit_file(repo, "life/todo.md", "todo\n")
    args = {"repo": str(repo), "prompt": "tidy", "kind": "life", **extra}

    if refusal:
        with pytest.raises(DaemonRequestError, match=refusal):
            await daemon.call("create_manager", **args)
        return
    agent = await daemon.call("create_manager", **args)
    await daemon.wait_for_state(agent["id"], "idle")

    assert agent["worktree"] is None
    assert Path(agent["repo_path"]) == repo / "life"
    assert daemon.factory.clients[-1].options.cwd == str(repo / "life")
    assert daemon.factory.clients[-1].queries[0].startswith("[Signal life job]")
