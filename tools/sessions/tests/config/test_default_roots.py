"""The default repo root: the folder that holds the Signal checkout."""

from pathlib import Path

import pytest

from claude_sessions.config import settings


@pytest.mark.parametrize("is_worktree", [False, True])
def test_the_default_root_is_the_folder_holding_the_main_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, is_worktree: bool
) -> None:
    checkout = tmp_path / "code" / "Signal"
    (checkout / ".git" / "worktrees" / "job").mkdir(parents=True)
    running_from = checkout
    if is_worktree:
        running_from = tmp_path / "elsewhere" / "job"
        running_from.mkdir(parents=True)
        gitdir = checkout / ".git" / "worktrees" / "job"
        (running_from / ".git").write_text(f"gitdir: {gitdir}\n", encoding="utf-8")
    monkeypatch.setattr(settings, "REPO_ROOT", running_from)

    assert settings.load_settings({}).repo_roots == ((tmp_path / "code").resolve(),)


def test_a_zip_copy_inside_another_repo_keeps_its_own_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "home" / ".git").mkdir(parents=True)
    copy = tmp_path / "home" / "Downloads" / "Signal"
    copy.mkdir(parents=True)
    monkeypatch.setattr(settings, "REPO_ROOT", copy)

    assert settings.load_settings({}).repo_roots == (tmp_path / "home" / "Downloads",)
