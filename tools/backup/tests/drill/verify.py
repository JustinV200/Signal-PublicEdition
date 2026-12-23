"""Compare a restore folder with what fixture.py expected.

    verify.py RESTORED EXPECT.json REMOTES [--other-pc]

Every file's SHA-256, the database's quick_check and row count, and every unpushed commit
fetched from its bundle into a fresh clone of the remote.
"""

import hashlib
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

from fixture import DATABASE, ROWS, git


def main(restored: Path, expect: Path, remotes: Path, other_pc: bool) -> int:
    wanted = json.loads(expect.read_text(encoding="utf-8"))
    bad = []
    files = wanted["files"]
    if other_pc:
        files = {k: v for k, v in files.items() if "tools/rooms/.state/" not in k}
        bad += [f"rooms state came back: {p}" for p in restored.rglob("*/tools/rooms/.state/*")]
    for name, sha in files.items():
        path = restored / name
        if not path.is_file():
            bad.append(f"missing: {name}")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            bad.append(f"differs: {name}")
    keys = [p for p in restored.rglob("*") if p.name in ("identity.json", "rooms.key")]
    bad += [f"a rooms key came back: {p}" for p in keys]
    bad += _database(restored / "signal" / DATABASE)
    commits = 0
    for name, shas in wanted["commits"].items():
        bad += _commits(restored / "git" / f"{name}.bundle", remotes / f"{name}.git", shas)
        commits += len(shas)
    for line in bad:
        print(line)
    print(f"checked {len(files)} files, {commits} unpushed commits, the database: {len(bad)} bad")
    return 1 if bad else 0


def _database(path: Path) -> list[str]:
    if not path.is_file():
        return ["missing: the database"]
    live = sqlite3.connect(path)
    try:
        verdict = live.execute("PRAGMA quick_check").fetchone()[0]
        rows = live.execute("SELECT count(*) FROM trade").fetchone()[0]
    finally:
        live.close()
    good = verdict == "ok" and rows == ROWS
    return [] if good else [f"database: {verdict}, {rows} rows of {ROWS}"]


def _commits(bundle: Path, remote: Path, shas: list[str]) -> list[str]:
    with tempfile.TemporaryDirectory() as folder:
        clone = Path(folder) / "clone"
        git(Path(folder), "clone", "-q", str(remote), str(clone))
        git(clone, "fetch", "-q", str(bundle.resolve()), "refs/*:refs/restored/*")
        bad = []
        for sha in shas:
            try:
                git(clone, "cat-file", "-e", f"{sha}^{{commit}}")
            except Exception:
                bad.append(f"commit not restored: {bundle.stem} {sha[:8]}")
        return bad


if __name__ == "__main__":
    restored, expect, remotes = map(Path, sys.argv[1:4])
    raise SystemExit(main(restored, expect, remotes, "--other-pc" in sys.argv))
