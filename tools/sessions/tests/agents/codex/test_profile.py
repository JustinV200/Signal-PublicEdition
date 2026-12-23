import os
from pathlib import Path

from claude_sessions.agents.claude.secret_rules import (
    SECRET_DIRS,
    SECRET_HOME_PATHS,
    SECRET_NAME_PATTERNS,
    SECRET_PROJECT_DIRS,
)
from claude_sessions.agents.codex.profile import filesystem_rules


def _rules(tmp_path: Path, monkeypatch, can_edit: bool = True):
    user, repo, signal = tmp_path / "user", tmp_path / "repo", tmp_path / "signal"
    (user / ".ssh").mkdir(parents=True)
    (user / "real-aws").mkdir()
    os.symlink(user / "real-aws", user / ".aws")
    repo.mkdir()
    (signal / "tools" / "browser" / ".profile").mkdir(parents=True)
    (signal / ".env").write_text("TOKEN=x", encoding="utf-8")
    monkeypatch.setenv("HOME", str(user))
    monkeypatch.setenv("USERPROFILE", str(user))
    home = tmp_path / "state" / "codex"
    rules = filesystem_rules(repo, home, can_edit, (signal,))
    return rules, user, home, signal


def test_covers_every_secret_pattern(tmp_path, monkeypatch):
    rules, _user, _home, signal = _rules(tmp_path, monkeypatch)
    inside = rules[":project_roots"]
    for name in SECRET_NAME_PATTERNS:
        assert inside[f"**/{name}"] == "none"
    for folder in (*SECRET_DIRS, *SECRET_PROJECT_DIRS):
        assert inside[f"**/{folder}"] == inside[f"**/{folder}/**"] == "none"
    for folder in SECRET_DIRS:
        assert rules[f"{signal}/tools/**/{folder}/**"] == "none"
    assert rules[str(signal / ".env")] == "none"
    assert rules[str(signal / "tools" / "browser" / ".profile")] == "none"
    assert (rules[":root"], rules[":slash_tmp"], inside["."]) == ("read", "write", "write")


def test_a_role_without_edit_only_reads_its_folder(tmp_path, monkeypatch):
    rules, *_ = _rules(tmp_path, monkeypatch, can_edit=False)
    assert rules[":project_roots"]["."] == "read"


def test_missing_paths_left_out(tmp_path, monkeypatch):
    rules, user, *_ = _rules(tmp_path, monkeypatch)
    assert rules[str(user / ".ssh")] == "none"
    assert rules[str(user / "real-aws")] == "none"  # A link is denied where it leads.
    missing = [entry for entry in SECRET_HOME_PATHS if not (user / entry).exists()]
    assert missing
    assert not any(str(user / entry) in rules for entry in missing)


def test_codex_home_denied(tmp_path, monkeypatch):
    rules, _user, home, _signal = _rules(tmp_path, monkeypatch)
    assert rules[str(home.resolve())] == "none"


def test_a_folder_inside_a_secret_path_is_not_denied_whole(tmp_path, monkeypatch):
    user = tmp_path / "user"
    cwd = user / ".ssh" / "project"
    cwd.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(user))
    monkeypatch.setenv("USERPROFILE", str(user))
    rules = filesystem_rules(cwd, tmp_path / "codex", True, ())
    assert str(user / ".ssh") not in rules


def test_a_private_jobs_worktree_is_denied(tmp_path, monkeypatch):
    rules, *_ = _rules(tmp_path, monkeypatch)
    folder = f"{tmp_path.resolve() / '.signal-worktrees'}/*/private-s-????????"
    assert rules[folder] == rules[f"{folder}/**"] == "none"
