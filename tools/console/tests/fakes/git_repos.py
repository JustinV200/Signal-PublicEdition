"""Temp git repos for the update tests: a bare repo standing in for the public edition, a
scratch clone that publishes to it, and the user's clone (`upstream` unset; the check adds it)."""

import subprocess
from dataclasses import dataclass
from pathlib import Path

IDENTITY = ["-c", "user.name=Test", "-c", "user.email=test@localhost"]


def git(repo: Path, *args: str) -> str:
    """Run git in `repo` (failing the test on a non-zero exit) and return its stdout."""
    result = subprocess.run(
        ["git", *IDENTITY, *args], cwd=repo, capture_output=True, text=True, check=True
    )
    return result.stdout.strip()


def commit_file(repo: Path, name: str, text: str) -> str:
    """Write `name`, commit it, and return the new HEAD."""
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", f"change {name}")
    return git(repo, "rev-parse", "HEAD")


@dataclass
class Repos:
    """The fake public edition (`bare`), a scratch clone to push to it (`publisher`) and
    the user's clone (`clone`)."""

    bare: Path
    publisher: Path
    clone: Path

    @property
    def upstream_url(self) -> str:
        return str(self.bare)

    def publish(self, name: str, text: str) -> None:
        """Commit a file upstream, as a new public-edition release would."""
        commit_file(self.publisher, name, text)
        git(self.publisher, "push", "-q", "origin", "main")


def make_repos(tmp_path: Path) -> Repos:
    """Create the three repos under `tmp_path`, both clones on main with two commits."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    bare, publisher, clone = tmp_path / "public.git", tmp_path / "publisher", tmp_path / "clone"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(bare))
    git(tmp_path, "clone", "-q", str(bare), str(publisher))
    git(publisher, "checkout", "-q", "-b", "main")
    commit_file(publisher, "README.md", "Signal\n")
    commit_file(publisher, "tools/mail/config.toml", "a = 1\n")
    git(publisher, "push", "-q", "origin", "main")
    git(tmp_path, "clone", "-q", str(bare), str(clone))
    return Repos(bare, publisher, clone)
