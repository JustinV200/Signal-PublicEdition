"""The drill's made-up PC, and the list of what a restore of it has to give back.

    fixture.py build ROOT          code/{Signal,alpha,beta}, remotes/ and home/ under ROOT
    fixture.py expect ROOT OUT     write OUT: {path in a restore: sha256} and unpushed commits
    fixture.py writer DATABASE     keep a WAL database open with a transaction going, for ever

Runs on Windows and Linux. Everything in it is made up.
"""

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

REPOS = ("Signal", "alpha", "beta")
DATABASE = "life/trades.db"
ROWS = 500
_GIT_ENV = {
    "GIT_AUTHOR_NAME": "drill",
    "GIT_AUTHOR_EMAIL": "drill@example.invalid",
    "GIT_COMMITTER_NAME": "drill",
    "GIT_COMMITTER_EMAIL": "drill@example.invalid",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}


def git(folder: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(folder), *args],
        env={**os.environ, **_GIT_ENV},
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def _commit(repo: Path, name: str, text: str) -> None:
    write(repo / name, text)
    git(repo, "add", name)
    git(repo, "commit", "-q", "-m", name)


def _make_repo(root: Path, name: str) -> Path:
    """A pushed repo, then two stashes, an unpushed branch and commit, and dirty files."""
    repo, remote = root / "code" / name, root / "remotes" / f"{name}.git"
    repo.mkdir(parents=True, exist_ok=True)
    remote.mkdir(parents=True)
    git(remote, "init", "-q", "--bare", "-b", "main")
    git(repo, "init", "-q", "-b", "main")
    _commit(repo, "readme.txt", f"{name}\n")
    git(repo, "remote", "add", "origin", str(remote))
    git(repo, "push", "-q", "origin", "main")
    for number in (1, 2):
        write(repo / "readme.txt", f"stash {number}\n")
        git(repo, "stash", "-q")
    git(repo, "checkout", "-q", "-b", "feature")
    _commit(repo, "feature.txt", "unpushed branch\n")
    git(repo, "checkout", "-q", "main")
    _commit(repo, "local.txt", "unpushed commit\n")
    write(repo / "readme.txt", "changed, not committed\n")
    write(repo / "notes" / "untracked.txt", "untracked\n")
    return repo


def build(root: Path) -> None:
    signal, home = root / "code" / "Signal", root / "home"
    write(signal / ".gitignore", ".env\nlife/\n.claude/\n.scratch/\ntools/\n")
    _make_repo(root, "Signal")
    for name in REPOS[1:]:
        _make_repo(root, name)
    for number in range(40):
        write(signal / "life" / "areas" / f"note {number}.md", f"note {number}\n" * 50)
    write(signal / "life" / "a $b [c] é.md", "an odd name\n")
    write(signal / ".env", "TOKEN=made-up\n")
    worktree = signal / ".claude" / "worktrees" / "w1"
    git(signal, "worktree", "add", "-q", "-b", "w1", str(worktree))
    _commit(worktree, "in-worktree.txt", "unpushed in a worktree\n")
    write(worktree / ".scratch" / "result.txt", "a saved result\n")
    state = signal / "tools" / "rooms" / ".state"
    write(state / "identity.json", '{"made": "up"}')
    write(state / "rooms.json", '{"rooms": ["club"]}')
    write(home / "Signal Rooms" / "club" / "minutes.txt", "minutes\n")
    if os.name != "nt":
        write(home / ".local" / "share" / "signal" / "rooms.key", "made-up rooms key")
    write(home / ".claude" / "projects" / "drill" / "session.jsonl", '{"made": "up"}\n')
    write(home / ".claude.json", "{}\n")


def writer(database: Path) -> None:
    live = sqlite3.connect(database, isolation_level=None)
    live.execute("PRAGMA journal_mode=WAL")
    live.execute("PRAGMA wal_autocheckpoint=0")
    live.execute("CREATE TABLE IF NOT EXISTS trade (id INTEGER PRIMARY KEY, note TEXT)")
    live.execute("BEGIN")
    live.executemany("INSERT INTO trade (note) VALUES (?)", [("made up",)] * ROWS)
    live.execute("COMMIT")
    live.execute("BEGIN IMMEDIATE")
    live.execute("INSERT INTO trade (note) VALUES ('never committed')")
    print("writing", flush=True)
    while True:
        time.sleep(60)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _files(folder: Path):
    return (path for path in folder.rglob("*") if path.is_file())


def _expected_files(root: Path) -> dict[str, str]:
    """{path in a restore folder: sha256}. The rooms identity and key never come to a folder."""
    signal, home = root / "code" / "Signal", root / "home"
    found = {}
    for path in _files(signal):
        rel = path.relative_to(signal).as_posix()
        if rel.startswith((".git/", "tools/backup/", DATABASE)) or rel.endswith("identity.json"):
            continue
        found[f"signal/{rel}"] = _sha(path)
    for folder, part in ((home / ".claude", "claude"), (home / "Signal Rooms", "rooms-folders")):
        for path in _files(folder):
            found[f"{part}/{path.relative_to(folder).as_posix()}"] = _sha(path)
    found["claude-json/.claude.json"] = _sha(home / ".claude.json")
    for name in REPOS[1:]:
        for rel in ("readme.txt", "notes/untracked.txt"):
            found[f"git/{name}/worktrees/0/{rel}"] = _sha(root / "code" / name / rel)
    return found


def _unpushed(repo: Path) -> list[str]:
    commits = git(repo, "rev-list", "--all", "--not", "origin/main").split()
    commits += git(repo, "log", "-g", "--format=%H", "refs/stash").split()
    return sorted(set(commits))


def expect(root: Path, out: Path) -> None:
    found = {
        "files": _expected_files(root),
        "commits": {name: _unpushed(root / "code" / name) for name in REPOS},
    }
    out.write_text(json.dumps(found, indent=1), encoding="utf-8")


if __name__ == "__main__":
    command, first = sys.argv[1], Path(sys.argv[2])
    if command == "build":
        build(first)
    elif command == "expect":
        expect(first, Path(sys.argv[3]))
    elif command == "writer":
        writer(first)
    else:
        raise SystemExit(f"unknown command {command}")
