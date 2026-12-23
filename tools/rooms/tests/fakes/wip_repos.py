"""Real-git helpers for the WIP bundle tests: a bare remote with member clones, a state hash
(what must stay the same on a receiver) and a bundle header forger.

Used by tests/code/bundle. No network: the "remote" is a bare repo in the temp folder.
"""

import hashlib
import subprocess
from dataclasses import dataclass
from pathlib import Path

from signal_rooms.code.repos import LinkedRepo, remote_key, repo_id

# Valid identity fingerprints (8 groups of 4 base32 characters).
FP_A = "-".join(["AAAA"] * 8)
FP_B = "-".join(["BBBB"] * 8)
FP_C = "-".join(["CCCC"] * 8)


def git(path: Path, *args: str) -> str:
    """Run git in `path` for test setup (the member's own config applies)."""
    done = subprocess.run(
        ["git", "-C", str(path), *args], capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


@dataclass
class Clone:
    """A member's clone of the shared remote and its LinkedRepo."""

    path: Path
    remote: Path

    @property
    def repo(self) -> LinkedRepo:
        key = remote_key(str(self.remote))
        return LinkedRepo(repo_id(key), str(self.path), str(self.remote), key, "origin", 0)

    def git(self, *args: str) -> str:
        return git(self.path, *args)

    def write(self, name: str, text: str) -> None:
        (self.path / name).write_text(text)

    def commit_all(self, message: str = "work") -> None:
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def state(self, skip: str = "refs/signal/peers/") -> tuple:
        """Hashes of the index, HEAD, every ref outside `skip` and every worktree file."""
        index = hashlib.sha256((self.path / ".git" / "index").read_bytes()).hexdigest()
        refs = [r for r in self.git("for-each-ref").splitlines() if f"\t{skip}" not in r]
        head = self.git("symbolic-ref", "HEAD")
        files = {
            str(p.relative_to(self.path)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in self.path.rglob("*")
            if p.is_file() and ".git" not in p.relative_to(self.path).parts
        }
        return index, head, refs, files


def make_remote(root: Path) -> Path:
    """A bare remote on `main` seeded with README.md, app.py and .env (OLD=1)."""
    remote, seed = root / "remote.git", root / "seed"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
    subprocess.run(["git", "clone", "-q", str(remote), str(seed)], check=True)
    files = {"README.md": "hi\n", "app.py": "line1\nline2\nline3\n", ".env": "OLD=1\n"}
    for name, text in files.items():
        (seed / name).write_text(text)
    git(seed, "config", "user.name", "Seed")
    git(seed, "config", "user.email", "seed@x.test")
    git(seed, "add", "-A")
    git(seed, "commit", "-qm", "seed")
    git(seed, "push", "-q", "origin", "HEAD:main")
    return remote


def make_clone(root: Path, remote: Path, name: str) -> Clone:
    """A member's clone of `remote` at `root/name` with a user name and email set."""
    path = root / name
    subprocess.run(["git", "clone", "-q", str(remote), str(path)], check=True)
    git(path, "config", "user.name", f"Member {name}")
    git(path, "config", "user.email", f"{name}@real.test")
    return Clone(path, remote)


def forge(
    src: Path,
    dst: Path,
    refs: list[tuple[str, str]],
    prereqs: list[str],
    caps: tuple[str, ...] = (),
    version: int = 2,
) -> Path:
    """Write `dst`: a new bundle header (refs as (oid, name), prerequisite ids) over src's pack."""
    data = src.read_bytes()
    pack = data[data.index(b"\n\n") + 2 :]
    lines = [f"# v{version} git bundle", *caps]
    lines += [f"-{oid} comment" for oid in prereqs] + [f"{oid} {name}" for oid, name in refs]
    dst.write_bytes(("\n".join(lines) + "\n\n").encode("ascii") + pack)
    return dst
