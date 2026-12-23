"""Update and undo: local edits survive both, undo lands on the old sha, a merge-time clash is
aborted cleanly, and undo is never offered once the user has committed since."""

import os
from pathlib import Path

import pytest
from conftest import fake_post_tools
from fakes.git_repos import Repos, commit_file, git

from signal_console.updates import UpdateBusy, UpdateService
from signal_console.updates.apply import apply_update
from signal_console.updates.gitops import Git
from signal_console.updates.poststeps import PostSteps
from signal_console.updates.state import load_state, update_state
from signal_console.updates.undo import COMMITTED_SINCE


def test_apply_commits_local_edits_and_undo_restores_them(repos: Repos, tmp_path: Path) -> None:
    repos.publish("tools/mail/pyproject.toml", "[project]\n")
    (repos.clone / "README.md").write_text("Signal, my copy\n", encoding="utf-8")
    (repos.clone / "notes.txt").write_text("mine\n", encoding="utf-8")
    calls: list[tuple[str, ...]] = []
    service = UpdateService(
        repos.clone, tmp_path / "update.json", fake_post_tools(calls), repos.upstream_url
    )
    assert service.check()["state"] == "available"
    pre_sha = git(repos.clone, "rev-parse", "HEAD")

    assert service.apply(lambda line: None)
    # The edits are in their own commit, upstream's file is merged, nothing is left dirty.
    saved = git(repos.clone, "log", "-1", "--format=%s", "HEAD~1")
    assert saved.startswith("Local changes before update")
    assert (repos.clone / "tools/mail/pyproject.toml").exists()
    assert git(repos.clone, "status", "--porcelain") == ""
    assert ("run", repos.clone.name, "setup", "sync", "mail") in calls
    assert calls[-1] == ("console", "False")
    view = service.view()
    assert (view["state"], view["can_undo"], view["running"]) == ("up_to_date", True, False)

    assert service.undo(lambda line: None)
    assert git(repos.clone, "rev-parse", "HEAD") == pre_sha
    assert (repos.clone / "README.md").read_text(encoding="utf-8") == "Signal, my copy\n"
    assert (repos.clone / "notes.txt").exists()
    assert not (repos.clone / "tools/mail/pyproject.toml").exists()
    assert service.view()["can_undo"] is False


def test_a_second_update_is_refused_while_one_runs(repos: Repos, tmp_path: Path) -> None:
    state_path = tmp_path / "update.json"
    service = UpdateService(repos.clone, state_path, fake_post_tools(), repos.upstream_url)
    update_state(state_path, state="available", running=os.getpid())
    assert service.apply_refusal() == "An update is already running."
    with pytest.raises(UpdateBusy):
        service.apply(lambda line: None)


def test_a_clash_found_only_by_the_merge_is_aborted_and_kept_undoable(
    repos: Repos, tmp_path: Path
) -> None:
    repos.publish("tools/mail/config.toml", "a = 2\n")
    (repos.clone / "tools/mail/config.toml").write_text("a = 3\n", encoding="utf-8")
    state_path = tmp_path / "update.json"
    service = UpdateService(repos.clone, state_path, fake_post_tools(), repos.upstream_url)
    service.check()  # adds and fetches upstream; the clash reads needs_claude
    lines: list[str] = []

    # Called directly, as if the check had wrongly said clean.
    assert not apply_update(
        Git(repos.clone), state_path, PostSteps(repos.clone, fake_post_tools()), lines.append
    )
    state = load_state(state_path)
    assert (state["state"], state["conflicts"]) == ("needs_claude", ["tools/mail/config.toml"])
    assert not (repos.clone / ".git" / "MERGE_HEAD").exists()
    assert git(repos.clone, "rev-parse", "HEAD") == state["local_commit_sha"]
    assert any("CONFLICT" in line for line in lines)  # git's own words reach the log
    assert service.view()["can_undo"]

    # A commit after the update: undo would drop it, so it's no longer offered.
    commit_file(repos.clone, "later.txt", "later\n")
    assert service.view()["can_undo"] is False
    assert service.undo_refusal() == COMMITTED_SINCE
