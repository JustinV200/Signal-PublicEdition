"""A bare remote plus a member clone for the snapshot tests (real git, no network)."""

import hashlib
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from signal_rooms.code.repos import LinkedRepo, RepoRules


def git(path: Path, *args: str) -> str:
    """Run git in `path` for test setup (the member's own config applies)."""
    done = subprocess.run(
        ["git", "-C", str(path), *args], capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


@dataclass
class Clone:
    """The member's clone and its LinkedRepo; `linked(rules)` swaps the sharing rules."""

    path: Path

    def git(self, *args: str) -> str:
        return git(self.path, *args)

    def linked(self, **rules) -> LinkedRepo:
        return LinkedRepo("0" * 16, str(self.path), "u", "k", "origin", 0, RepoRules(**rules))

    def write(self, name: str, text: str) -> None:
        target = self.path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    def commit_all(self, message: str = "work") -> None:
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def state(self) -> tuple:
        """Index hash, refs (not refs/signal), stash and every working-tree file's hash."""
        index = hashlib.sha256((self.path / ".git" / "index").read_bytes()).hexdigest()
        refs = [r for r in self.git("for-each-ref").splitlines() if "refs/signal/" not in r]
        files = {
            str(p.relative_to(self.path)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in self.path.rglob("*")
            if p.is_file() and ".git" not in p.relative_to(self.path).parts
        }
        return index, refs, self.git("stash", "list"), files


@pytest.fixture
def clone(tmp_path) -> Clone:
    remote, seed, member = tmp_path / "remote.git", tmp_path / "seed", tmp_path / "clone"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
    subprocess.run(["git", "clone", "-q", str(remote), str(seed)], check=True)
    for name, text in {
        "README.md": "hi\n",
        "app.py": "v1\n",
        "config/settings.json": "{}\n",
        ".env": "OLD=1\n",
    }.items():
        (seed / name).parent.mkdir(exist_ok=True)
        (seed / name).write_text(text)
    git(seed, "config", "user.name", "Seed")
    git(seed, "config", "user.email", "seed@x.test")
    git(seed, "add", "-A")
    git(seed, "commit", "-qm", "seed")
    git(seed, "push", "-q", "origin", "HEAD:main")
    subprocess.run(["git", "clone", "-q", str(remote), str(member)], check=True)
    git(member, "config", "user.name", "Member Real")
    git(member, "config", "user.email", "member@real.test")
    return Clone(member)
