"""Live databases go into the snapshot as whole copies."""

import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

CRASH = """
import os, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
db.execute("PRAGMA journal_mode=wal")
db.execute("PRAGMA wal_autocheckpoint=0")
db.execute("CREATE TABLE t(x)")
db.execute("INSERT INTO t VALUES (1), (2)")
db.commit()
os._exit(0)
"""


def rows(database: Path) -> list[int]:
    with closing(sqlite3.connect(database)) as db:
        return [row[0] for row in db.execute("SELECT x FROM t ORDER BY x")]


def test_closed_wal_database_is_copied_without_writing_beside_it(paths, stage):
    state = paths.repo_root / "tools" / "x" / ".state"
    state.mkdir(parents=True)
    with closing(sqlite3.connect(state / "closed.db")) as db:
        db.execute("PRAGMA journal_mode=wal")
        db.execute("CREATE TABLE t(x)")
        db.execute("INSERT INTO t VALUES (1)")
        db.commit()

    assert not stage().problems

    assert [path.name for path in state.iterdir()] == ["closed.db"]
    assert rows(paths.staging / "db" / "signal" / "tools" / "x" / ".state" / "closed.db") == [1]


def test_database_with_open_writer_is_copied_whole(paths, stage):
    state = paths.repo_root / "tools" / "x" / ".state"
    state.mkdir(parents=True)
    crashed = state / "crashed.sqlite"
    subprocess.run([sys.executable, "-c", CRASH, str(crashed)], check=True)
    (state / "crashed.sqlite-shm").unlink(missing_ok=True)
    with closing(sqlite3.connect(state / "busy.db")) as writer:
        writer.execute("CREATE TABLE t(x)")
        writer.execute("INSERT INTO t VALUES (1)")
        writer.commit()
        writer.execute("INSERT INTO t VALUES (2)")  # left open

        staging = stage()

    copies = paths.staging / "db" / "signal" / "tools" / "x" / ".state"
    assert not staging.problems
    assert rows(copies / "busy.db") == [1]
    assert rows(copies / "crashed.sqlite") == [1, 2]
    excluded = staging.exclude_file.read_text(encoding="utf-8").splitlines()
    assert str(crashed) in excluded and f"{crashed}-wal" in excluded
