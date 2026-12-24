"""is_reader: plain reads of the folder's own files pass; anything else is the owner's call."""

import os
import shutil
import sys
from pathlib import Path

import pytest

from claude_sessions.agents.local import is_reader

pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or not shutil.which("rg"), reason="local agents are Linux only"
)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    folder = tmp_path.resolve() / "repo"
    (folder / "sub").mkdir(parents=True)
    (folder / "a.txt").write_text("a")
    (folder / ".env.example").write_text("A=")
    (tmp_path / "out.txt").write_text("o")
    (folder / "out-link").symlink_to(tmp_path / "out.txt")
    return folder


@pytest.mark.parametrize(
    "command",
    [
        "pwd",
        "ls",
        "ls -la sub",
        "cat -n a.txt",
        "cat 'a.txt' \"sub/b c\"",
        "head -20 a.txt",
        "tail -n +5 a.txt",
        "wc -l a.txt",
        "grep -rn 'a|b$' sub",
        "grep -e x a.txt",
        "rg 'class \\w+' src",
        "rg -n -C 3 -g '*.py' x",
        "rg --files",
    ],
)
def test_reads_run(folder: Path, command: str) -> None:
    assert is_reader(command, folder)


@pytest.mark.parametrize(
    "command",
    [
        "",
        " ls",
        "ls;id",
        "ls | sh",
        "ls > x",
        "ls\nid",
        "ls\tsub",
        "ls & id",
        "ls $(id)",
        "ls `id`",
        "ls $HOME",
        "ls ~",
        "ls *",
        "ls {a,b}",
        'ls "$HOME"',
        "ls 'a'b",
        "cat 'a",
        "A=1 ls",
        "'ls' x;",
        "/bin/ls",
        "rm a.txt",
        "find . -delete",
        "git status",
        "sed -i s/a/b/ a.txt",
        "cat",
        "cat -",
        "cat /etc/hostname",
        "cat ../out.txt",
        "cat out-link",
        "cat .env",
        "cat " + "x" * 300,  # looking at it is an error, so the owner is asked
        "head -n x a.txt",
        "tail -f a.txt",
        "wc --files0-from=a.txt",
        "grep x",
        "grep -R x .",
        "grep --dereference-rec x .",
        "grep -f /etc/hostname a.txt",
        "rg --pre=sh x",
        "rg --pre sh x",
        "rg -L x",
        "rg -f /etc/hostname",
        "rg -z x",
        "rg x /etc",
        "rg --hostname-bin=sh x",
        "rg",
    ],
)
def test_anything_else_asks(folder: Path, command: str) -> None:
    assert not is_reader(command, folder)


@pytest.mark.parametrize(
    "path", ["prod.env", "sub/.env", ".state/x", "tools/browser/.profile/x", ".signal-worktrees/x"]
)
def test_a_search_asks_where_a_secret_is(folder: Path, path: str) -> None:
    (folder / path).parent.mkdir(parents=True, exist_ok=True)
    (folder / path).write_text("TOKEN")
    # The first word is a pattern, so the whole folder is searched.
    assert not is_reader("rg sub", folder)
    assert not is_reader("grep -r x sub", folder)
    assert is_reader("cat a.txt", folder)


@pytest.mark.parametrize("secret", ["tools/browser/.profile/Cookies", ".state/repo/x"])
def test_a_folder_in_the_middle_of_a_secret_name_asks(tmp_path: Path, secret: str) -> None:
    path = tmp_path.resolve() / secret
    path.parent.mkdir(parents=True)
    path.write_text("TOKEN")
    agents_folder = path.parents[1] if path.name == "Cookies" else path.parent
    assert not is_reader("grep -r TOKEN", agents_folder)


def test_only_a_private_job_searches_its_worktree(tmp_path: Path) -> None:
    repo = tmp_path.resolve() / ".signal-worktrees" / "demo"
    private, ordinary = repo / "private-s-0123abcd", repo / "s-0123abcd"
    for folder in (private, ordinary):
        folder.mkdir(parents=True)
    assert is_reader("rg x", private) and is_reader("rg x", ordinary)
    assert not is_reader("rg x", repo) and not is_reader("grep x .", repo)
    assert is_reader("ls -R", private) and not is_reader("ls -R", repo)


def test_a_search_of_a_linked_home_asks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    real, link = tmp_path.resolve() / "real", tmp_path.resolve() / "home"
    (real / ".ssh").mkdir(parents=True)
    link.symlink_to(real)
    monkeypatch.setenv("HOME", str(link))
    assert not is_reader("rg TOKEN", real)


@pytest.mark.parametrize("entry", ["", ".", "bin", "{folder}/bin"])
def test_a_program_of_the_agents_own_asks(
    folder: Path, monkeypatch: pytest.MonkeyPatch, entry: str
) -> None:
    (folder / "bin").mkdir()
    planted = folder / "bin" / "ls"
    planted.write_text("#!/bin/sh\n")
    planted.chmod(0o755)
    monkeypatch.setenv("PATH", entry.format(folder=folder) + os.pathsep + os.environ["PATH"])
    assert not is_reader("ls", folder)
