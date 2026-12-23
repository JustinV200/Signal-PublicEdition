"""Names from the other PC, and blobs that stay apart between listings."""

import hashlib
import io
from dataclasses import replace
from pathlib import Path

import pytest
from support.disk_pcs import (  # noqa: F401
    commit,
    files_below,
    move,
    new_repo,
    pcs,
    plan,
    put,
    send,
)

from signal_fleet.errors import Refused
from signal_fleet.move import Entry, Listing, Roots
from signal_fleet.paths import FleetPaths
from signal_fleet.payload import Staging, windows_problem
from signal_fleet.place import place_all

ROOTS = Roots("linux", "/a/Signal", "/h", {"signal": "/a/Signal"})


@pytest.mark.parametrize(
    ("part", "rel", "roots"),
    [
        ("signal", "", ROOTS),
        ("signal", "/etc/passwd", ROOTS),
        ("signal", "a/../../b", ROOTS),
        ("signal", "./a", ROOTS),
        ("signal", "a//b", ROOTS),
        ("signal", "a\\..\\b", ROOTS),
        ("signal", "C:/x", ROOTS),
        ("signal", "a/C:x", ROOTS),
        ("signal", "a\0b", ROOTS),
        ("signal", ".GIT/hooks/post-checkout", ROOTS),
        ("nowhere", "a", ROOTS),
        ("worktree:/not/listed", "a", ROOTS),
        ("signal", "a", replace(ROOTS, parts={"signal": "/a/../etc"})),
        ("signal", "a", replace(ROOTS, repo_root="relative")),
    ],
)
def test_received_names(tmp_path, part, rel, roots):
    staging = Staging(FleetPaths(tmp_path / "Signal", tmp_path), "m1")
    listing = Listing((Entry(part, rel, 1, 1, False),), (), roots, ())
    with pytest.raises(Refused):
        staging.save_listing(listing)
    assert not staging.root.exists()


@pytest.mark.parametrize(
    "rel", ["a:b", "what?", "CON", "com1.txt", "x/nul", "dot.", "space ", "tab\tx", "a\udcff"]
)
def test_names_windows_cannot_hold(rel):
    assert windows_problem(rel)
    assert not windows_problem("tools/console/.state/a b.json")


def test_windows_target_names_what_it_cannot_hold(pcs):  # noqa: F811
    old, new = pcs
    put(old.root / ".scratch" / "Case.txt", "1")
    listing, staging = send(old, new)
    extra = [replace(listing.entries[0], rel=rel) for rel in (".scratch/CON", ".scratch/case.TXT")]
    for entry in extra:
        staging.store(entry, io.BytesIO(b"1" + hashlib.sha256(b"1").digest()))
    listing = replace(listing, entries=(*listing.entries, *extra))
    windows = Roots("win32", str(new.root), str(new.home), {"signal": str(new.root)})
    from signal_fleet.place import prepare

    prepared = prepare(staging, listing, windows, new.paths)

    assert {note.id for note in prepared.named} >= {
        "name:signal/.scratch/CON",
        "case:signal/.scratch/case.TXT",
    }
    assert not any(step.rel.endswith("CON") for step in prepared.steps)


def test_new_listing_keeps_blobs_apart(pcs):  # noqa: F811
    old, new = pcs
    for name in ("b", "d", "f"):
        put(old.root / ".scratch" / name, name * 3)
    _, staging = send(old, new)
    (old.root / ".scratch" / "b").unlink()
    put(old.root / ".scratch" / "a", "aaa")
    put(old.root / ".scratch" / "e", "eee")
    kept = sorted(staging.root.glob("files/*/*"))

    listing, staging = send(old, new)

    assert len([blob for blob in kept if blob.exists()]) == len(kept) - 1  # "b" is gone
    prepared = plan(new, listing, staging)
    place_all(staging, new.paths)
    arrived = files_below(new.root / ".scratch")
    assert arrived == files_below(old.root / ".scratch")
    assert not prepared.problems


def test_only_what_is_new_or_damaged_is_asked_for_again(pcs):  # noqa: F811
    old, new = pcs
    put(old.root / ".scratch" / "a", "aaa")
    listing, staging = send(old, new)
    assert staging.missing(listing) == []
    entry = listing.entries[0]
    assert not staging.store(entry, io.BytesIO(b"x" * entry.size + bytes(32)))
    assert not staging.store(entry, io.BytesIO(b"x"))
    changed = replace(listing, entries=(replace(entry, mtime_ns=entry.mtime_ns + 1),))
    assert staging.missing(changed) == [entry.key]


def test_lost_blob_is_named(pcs):  # noqa: F811
    old, new = pcs
    put(old.root / ".scratch" / "a", "aaa")
    listing, staging = send(old, new)
    plan(new, listing, staging)
    entry = next(e for e in listing.entries if e.rel == ".scratch/a")
    staging.blob(entry.key).unlink()

    notes = place_all(staging, new.paths)

    assert any("signal/.scratch/a is still on the old PC" in note.words for note in notes)
    assert not (new.root / ".scratch" / "a").exists()


@pytest.mark.parametrize("target", [".local/share/signal/identity", "extra-repo/.git/description"])
def test_sealed_stores_and_git_folders_are_never_written(pcs, target):  # noqa: F811
    old, new = pcs
    listing, staging = send(old, new)
    other = new_repo(old.parent / "extra-repo")
    commit(other, "one", **{"x": "x"})
    old.gits = [other]
    listing, staging = send(old, new)
    base = old.home if target.startswith(".local") else old.parent
    folder, name = (base / target).parent, (base / target).name
    roots = replace(listing.roots, parts={**listing.roots.parts, "extra:1": str(folder)})
    entry = Entry("extra:1", name, 1, 1, False)
    assert staging.store(entry, io.BytesIO(b"1" + hashlib.sha256(b"1").digest()))
    listing = replace(listing, roots=roots, entries=(*listing.entries, entry))

    prepared = plan(new, listing, staging)

    step = next(step for step in prepared.steps if step.key == entry.key)
    assert Path(step.target).is_relative_to(new.paths.from_old_pc), step.target


def test_a_damaged_bundle_does_not_leave_an_earlier_one(pcs):  # noqa: F811
    old, new = pcs
    _, staging = send(old, new)
    assert staging.bundle(0).is_file()
    assert not staging.store_bundle(0, io.BytesIO(b"x" + bytes(32)), 1)
    assert not staging.bundle(0).exists()
