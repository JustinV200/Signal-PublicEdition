"""Placing files: what's kept, what goes where, and what needs care."""

import json
import os
import sqlite3
from contextlib import closing

import pytest
from support.disk_pcs import MIGRATION, commit, files_below, move, pcs, plan, put, send  # noqa: F401

from signal_fleet.errors import FleetError
from signal_fleet.place import files, load_prepared, place_all, targets


def test_each_kind_of_file_lands(pcs):  # noqa: F811
    old, new = pcs
    put(old.root / ".env", "A=1\nB=2\n")
    put(new.root / ".env", "A=mine\n")
    put(old.root / ".claude" / "settings.local.json", "{}")
    put(old.root / "tools" / "x" / "config.toml", "a = 1\n")
    put(new.root / "tools" / "x" / "config.toml", "a = 2\n")
    put(old.root / "tools" / "y" / "config.toml", "a = 1\n")
    agents = json.dumps({"cwd": str(old.root), "gone": str(old.root / "nowhere")})
    put(old.root / "tools" / "sessions" / ".state" / "agents.json", agents)
    project = "".join(c if c.isalnum() else "-" for c in str(old.root))
    put(old.home / ".claude" / "projects" / project / "memory.md", "remember")
    put(new.home / ".claude" / "settings.json", "new")
    put(old.home / ".claude" / "settings.json", "old")
    put(old.home / ".claude.json", "{}")

    prepared, notes = move(old, new)

    assert (new.root / ".env").read_bytes() == b"A=mine\nB=2\n"
    assert not (new.root / ".claude" / "settings.local.json").exists()
    assert (new.paths.from_old_pc / ".claude" / "settings.local.json").exists()
    assert (new.paths.from_old_pc / "claude" / "settings.json").read_text() == "old"
    assert (new.paths.from_old_pc / "claude-json" / ".claude.json").exists()
    assert (new.root / "tools" / "x" / "config.toml").read_text() == "a = 2\n"
    assert (new.root / "tools" / "y" / "config.toml").read_text() == "a = 1\n"
    assert prepared.left_behind == (("x", "tools/x/config.toml", "own"),)
    there = json.loads((new.root / "tools" / "sessions" / ".state" / "agents.json").read_text())
    assert there["cwd"] == str(new.root)
    assert any("the path in gone" in note.words for note in notes)
    renamed = "".join(c if c.isalnum() else "-" for c in str(new.root))
    assert (new.home / ".claude" / "projects" / renamed / "memory.md").read_text() == "remember"
    replaced = new.paths.replaced(MIGRATION)
    assert (replaced / "signal" / ".env").read_bytes() == b"A=mine\n"
    if os.name != "nt":
        assert (new.root / ".env").stat().st_mode & 0o777 == 0o600
    # No received copy of a merged file, which holds the same secrets, stays in staging.
    staged = files_below(new.paths.staging(MIGRATION))
    assert not any(b"B=2" in data for data in staged.values())


@pytest.mark.parametrize("case", ["committed", "edited", "none", "second move"])
def test_old_applications_arrive(pcs, case):  # noqa: F811
    old, new = pcs
    jobs = "life/areas/job-search/applications.csv"
    if case != "none":
        put(old.root / jobs, "a,b\n")
        commit(old.root, "jobs")
    if case == "edited":
        put(old.root / jobs, "a,b\nnew,row\n")
    if case == "second move":
        put(new.paths.old_applications, "stale")
    put(old.root / "tools" / "jobhunt" / ".state" / "runner.json", "{}")
    put(old.root / "tools" / "jobhunt" / ".state" / "accounts.json", "{}")

    listing, staging = send(old, new)
    plan(new, listing, staging)
    place_all(staging, new.paths)

    expected = (old.root / jobs).read_bytes() if case != "none" else b""
    assert new.paths.old_applications.read_bytes() == expected
    assert not any(e.rel.endswith(("runner.json", "accounts.json")) for e in listing.entries)
    assert not list(new.paths.replaced(MIGRATION).rglob("old-applications.csv"))


def test_database_placed_without_an_old_wal(pcs):  # noqa: F811
    old, new = pcs
    for pc, value in ((old, "old"), (new, "new")):
        path = pc.root / "tools" / "x" / ".state" / "a.db"
        path.parent.mkdir(parents=True)
        with closing(sqlite3.connect(path)) as database, database:
            database.execute("create table t (v)")
            database.execute("insert into t values (?)", (value,))
    put(new.root / "tools" / "x" / ".state" / "a.db-wal", "stale wal")

    move(old, new)

    state = new.root / "tools" / "x" / ".state"
    assert not (state / "a.db-wal").exists()
    assert list(new.paths.replaced(MIGRATION).rglob("a.db-wal"))
    with closing(sqlite3.connect(state / "a.db")) as database:
        assert database.execute("select v from t").fetchall() == [("old",)]


def test_a_link_on_the_new_pc_is_not_written_through(pcs):  # noqa: F811
    old, new = pcs
    put(old.root / ".scratch" / "d" / "a", "a")
    outside = new.parent / "outside"
    outside.mkdir()
    (new.root / ".scratch").mkdir()
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(outside), str(new.root / ".scratch" / "d"))
    else:
        os.symlink(outside, new.root / ".scratch" / "d")

    move(old, new)

    assert not list(outside.iterdir())
    assert (new.paths.from_old_pc / ".scratch" / "d" / "a").read_text() == "a"


def test_no_room_is_a_problem_before_ready(pcs, monkeypatch):  # noqa: F811
    old, new = pcs
    put(old.root / ".scratch" / "a", "a")
    listing, staging = send(old, new)
    monkeypatch.setattr(targets, "SPARE_BYTES", 1 << 60)
    assert any("not enough room" in words for words in plan(new, listing, staging).problems)


def test_a_file_held_open_stops_and_a_rerun_goes_on(pcs, monkeypatch):  # noqa: F811
    old, new = pcs
    put(old.root / ".scratch" / "a", "from old")
    put(new.root / ".scratch" / "a", "mine")
    listing, staging = send(old, new)
    plan(new, listing, staging)
    real = files.relocate

    def held(source, target):
        raise PermissionError("held")

    monkeypatch.setattr(files, "relocate", held)
    monkeypatch.setattr(files, "HELD_WAIT_S", 0)
    with pytest.raises(FleetError, match="held open"):
        place_all(staging, new.paths)
    monkeypatch.setattr(files, "relocate", real)

    place_all(staging, new.paths)

    assert (new.root / ".scratch" / "a").read_text() == "from old"
    assert (new.paths.replaced(MIGRATION) / "signal" / ".scratch" / "a").read_text() == "mine"
    assert load_prepared(staging).problems == ()
