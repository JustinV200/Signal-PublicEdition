"""The real `backup sources --json`, run on a made-up checkout and home: the contract holds."""

import os
import subprocess
from pathlib import Path

import pytest
from support.disk_pcs import MIGRATION, commit, new_repo, pcs, put  # noqa: F401

from signal_fleet.payload import collect, read_sources
from signal_fleet.proc import tool_argv

REPO = Path(__file__).resolve().parents[4]


@pytest.mark.skipif(
    not (REPO / "tools" / "backup" / "pyproject.toml").is_file(),
    reason="tools/backup isn't in this checkout yet",
)
def test_collect_reads_the_real_backup_sources(pcs):  # noqa: F811
    old, _ = pcs
    commit(new_repo(old.parent / "tool"), "one", **{"a.txt": "a"})
    put(old.root / ".env", "A=1\n")
    put(old.root / "tools" / "browser" / ".profile" / "Cookies", "c")
    put(old.home / ".claude" / "projects" / "p" / "memory.md", "m")
    put(old.home / ".claude" / ".credentials.json", "c")
    # One of each kind the backup leaves out, and an old chat: a move still takes all of them.
    lean = (
        "tools/browser/.screenshots/a.png",
        "tools/whiteboard/.state/snapshots/a.jpg",
        "tools/browser/.downloads/setup.exe",
        "tools/x/.logs/run.log",
        "tools/x/.state/run.log",
        ".scratch/shot.png",
    )
    for rel in lean:
        put(old.root / rel, "x")
    put(old.root / ".git" / "info" / "exclude", "tools/\n.scratch/\n")
    chats = ("p/old.jsonl", "p/s/subagents/a.jsonl", "p/s/tool-results/a.txt")
    for rel in chats:
        put(old.home / ".claude" / "projects" / rel, "{}")
    os.utime(old.home / ".claude" / "projects" / "p" / "old.jsonl", (0, 0))
    env = {name: value for name, value in os.environ.items() if name != "VIRTUAL_ENV"}
    env.update(SIGNAL_BACKUP_REPO_ROOT=str(old.root), SIGNAL_BACKUP_HOME=str(old.home))
    done = subprocess.run(
        tool_argv(REPO, "backup", "sources", "--json"),
        env=env,
        capture_output=True,
        check=True,
        timeout=600,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )

    sources = read_sources(done.stdout.decode("utf-8"))
    listing = collect(old.paths, sources, None, MIGRATION)

    assert [repo.part for repo in listing.repos] == ["signal", "git:tool"]
    entries = {(entry.part, entry.rel) for entry in listing.entries}
    assert entries == {
        ("signal", ".env"),
        ("claude", "projects/p/memory.md"),
        *(("signal", rel) for rel in lean),
        *(("claude", f"projects/{rel}") for rel in chats),
    }
