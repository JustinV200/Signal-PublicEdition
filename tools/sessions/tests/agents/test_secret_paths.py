"""secret_paths: every pattern the Claude adapter denies, and the ways round a name."""

from pathlib import Path

import pytest

from claude_sessions.agents.claude.secret_rules import SECRET_PATH_PATTERNS
from claude_sessions.agents.secret_paths import is_secret_path, secret_word


def _example(pattern: str, home: Path, repo: Path) -> Path:
    """A file the gitignore pattern covers."""
    pattern = pattern.replace("/**", "/x", 1) if pattern.endswith("/**") else pattern
    if pattern.startswith("~/"):
        return home / pattern[2:]
    if pattern.startswith("//**/"):
        return repo / pattern[5:].replace("*", "a")
    return Path(pattern[1:])  # "//abs" is the absolute "/abs".


def test_covers_every_claude_pattern(tmp_path: Path, monkeypatch) -> None:
    home, repo = tmp_path / "home", tmp_path / "repo"
    monkeypatch.setattr(Path, "home", lambda: home)
    missed = [p for p in SECRET_PATH_PATTERNS if not is_secret_path(_example(p, home, repo))]
    assert missed == []


@pytest.mark.parametrize(
    "name", [".ENV", "a/../.env", "sub/.State/token", ".ssh-not/../.env.local", "x.env"]
)
def test_other_spellings_are_secret(tmp_path: Path, name: str) -> None:
    assert is_secret_path(tmp_path / name)


@pytest.mark.parametrize("name", ["env", "environment.py", "src/state/a", ".envrc", "a.env.py"])
def test_ordinary_files_are_not(tmp_path: Path, name: str) -> None:
    assert not is_secret_path(tmp_path / name)


def test_link_to_env_is_secret(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("A=1")
    link = tmp_path / "notes.txt"
    try:
        link.symlink_to(tmp_path / ".env")
    except OSError:
        pytest.skip("no links here")
    assert is_secret_path(link)


@pytest.mark.parametrize(
    ("command", "is_named"),
    [
        ("cat .env", True),
        ("cat .env*", True),
        ("grep -r x .state/", True),
        ("cat ~/.ssh/id_rsa", True),
        ("python -c 'import os; os.environ'", False),
        ("ls .envrc", False),
        ("rg 'self.state'", False),
        ("rg 'user.profile|app.cache'", False),
        ("cat prod.env", True),
        ("ls a/.cache", True),
    ],
)
def test_command_words(command: str, is_named: bool) -> None:
    assert (secret_word(command) is not None) is is_named
