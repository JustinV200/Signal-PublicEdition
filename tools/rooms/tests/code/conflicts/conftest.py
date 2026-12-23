"""A member clone with a bare remote, and plumbing-only commit builders (real git, no network)."""

import hashlib
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from signal_rooms.code.repos import LinkedRepo

SEED = {
    "f.txt": "l1\nl2\nl3\n",
    "g.txt": "g\n",
    "b.bin": b"bin\0ary",
    "ren.txt": "r\n",
    "del.txt": "d\n",
}


@dataclass
class Repo:
    """The member's clone. `commit` builds commits without touching the worktree or index."""

    path: Path
    linked: LinkedRepo

    def git(self, *args: str, env: dict | None = None, data: bytes | None = None) -> str:
        done = subprocess.run(
            ["git", "-C", str(self.path), *args],
            input=data,
            capture_output=True,
            check=True,
            env={**os.environ, **(env or {})},
        )
        return done.stdout.decode().strip()

    def commit(self, parent: str | None, changes: dict[str, str | bytes | None]) -> str:
        """A commit on `parent` (None = root) with `changes`; a None value deletes the path."""
        env = {"GIT_INDEX_FILE": str(self.path.parent / "scratch-index")}
        self.git(*(["read-tree", parent] if parent else ["read-tree", "--empty"]), env=env)
        for name, content in changes.items():
            if content is None:
                self.git("update-index", "--force-remove", name, env=env)
                continue
            data = content.encode() if isinstance(content, str) else content
            oid = self.git("hash-object", "-w", "--no-filters", "--stdin", env=env, data=data)
            self.git("update-index", "--add", "--cacheinfo", f"100644,{oid},{name}", env=env)
        tree = self.git("write-tree", env=env)
        return self.git("commit-tree", *(["-p", parent] if parent else []), "-m", "x", tree)

    def move_main(self, changes: dict[str, str | bytes | None]) -> str:
        """Simulate a fetched upstream: a new commit on origin/main."""
        commit = self.commit(self.git("rev-parse", "refs/remotes/origin/main"), changes)
        self.git("update-ref", "refs/remotes/origin/main", commit)
        return commit

    def state(self) -> dict[str, str]:
        """The sha256 of every file under the clone, `.git` included."""
        return {
            str(p.relative_to(self.path)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in self.path.rglob("*")
            if p.is_file()
        }


@pytest.fixture
def repo(tmp_path) -> Repo:
    if shutil.which("git") is None:
        pytest.skip("git isn't installed")
    remote, clone = tmp_path / "remote.git", tmp_path / "clone"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(clone)], check=True)
    linked = LinkedRepo("0" * 16, str(clone), "u", "k", "origin", 0)
    made = Repo(clone, linked)
    made.git("config", "user.name", "Member")
    made.git("config", "user.email", "member@x.test")
    made.git("remote", "add", "origin", str(remote))
    made.git("update-ref", "refs/heads/main", made.commit(None, SEED))
    made.git("push", "-q", "origin", "main")
    made.git("reset", "-q", "--hard", "main")
    return made
