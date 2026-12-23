"""Real git from one PC to the other: everything arrives, and a rerun finishes what a kill cut."""

import json
import os
import subprocess
import time
from pathlib import Path

import pytest
from support.disk_pcs import (  # noqa: F401
    MIGRATION,
    commit,
    git,
    move,
    new_repo,
    pcs,
    plan,
    put,
    send,
)

from signal_fleet.link.wire import decode, encode
from signal_fleet.move import Listing
from signal_fleet.payload import collect
from signal_fleet.place import place_all


def busy_repo(folder):
    """Branches, two stashes, a detached worktree, a dirty, a staged and a deleted file."""
    git(folder, "config", "core.autocrlf", "true")
    commit(folder, "files", **{"a.txt": "a\n", "gone.txt": "g\n", "s.txt": "s\n"})
    git(folder, "tag", "-a", "v1", "-m", "v1")
    git(folder, "branch", "side")
    for n in (1, 2):
        put(folder / "a.txt", f"stash {n}\r\n")
        git(folder, "stash", "push", "-q", "-m", f"number {n}")
    put(folder / ".git" / "info" / "exclude", ".scratch/\nlocal.txt\n")
    git(folder, "remote", "add", "up", "https://me:secret@example.com/x.git")
    tree = folder.parent / f"{folder.name}-detached"
    git(folder, "worktree", "add", "-q", "--detach", str(tree))
    put(tree / "w.txt", "in the worktree\r\n")
    put(tree / ".scratch" / "n.md", "note")
    put(folder / "a.txt", "dirty\r\n")
    put(folder / "s.txt", "staged\r\n")
    git(folder, "add", "s.txt")
    put(folder / "forced.db", "added by force")  # ignored by *.db*, staged all the same
    git(folder, "add", "-f", "forced.db")
    (folder / "gone.txt").unlink()
    put(folder / "new.txt", "new\r\n")
    return tree


def state_of(folder):
    refs = git(folder, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads")
    return refs, git(folder, "status", "--porcelain", "--untracked-files=all")


def test_repo_arrives_whole(pcs):  # noqa: F811
    old, new = pcs
    tree = busy_repo(old.root)
    other = new_repo(old.parent / "tool")
    commit(other, "one", **{"x.txt": "x\n"})
    old.gits = [other]
    before = state_of(old.root)
    stashes = git(old.root, "stash", "list")
    index = (old.root / ".git" / "index").read_bytes()

    _, notes = move(old, new)

    assert state_of(old.root) == before
    assert (old.root / ".git" / "index").read_bytes() == index
    assert git(new.root, "rev-parse", "HEAD") == git(old.root, "rev-parse", "HEAD")
    assert git(new.root, "stash", "list") == stashes
    for ref in ("side", "v1"):
        assert git(new.root, "rev-parse", ref) == git(old.root, "rev-parse", ref)
    assert (new.root / "a.txt").read_bytes() == b"dirty\n"
    assert (new.root / "forced.db").read_bytes() == b"added by force"
    assert not (new.root / "gone.txt").exists()
    assert (new.root / "new.txt").read_bytes() == b"new\n"
    assert (new.root / "s.txt").read_bytes() == b"staged\n"
    there = new.parent / tree.name
    assert (there / "w.txt").read_bytes() == b"in the worktree\n"
    assert (there / ".scratch" / "n.md").read_text() == "note"
    assert git(there, "rev-parse", "HEAD") == git(tree, "rev-parse", "HEAD")
    assert ".scratch" not in git(there, "status", "--porcelain")
    assert git(new.root, "remote", "get-url", "up") == "https://example.com/x.git"
    assert git(new.parent / "tool", "log", "--format=%s") == "one"
    assert git(new.root, "for-each-ref", "refs/fleet") == ""
    assert not [note for note in notes if note.id.startswith("placed:")], notes


def test_collect_twice_gives_one_digest(pcs):  # noqa: F811
    old, _ = pcs
    busy_repo(old.root)
    (old.root / ".git" / "info" / "exclude").write_bytes(b".scratch/\n\xff\n")
    first = collect(old.paths, old.sources(), None, MIGRATION)
    time.sleep(2)
    second = collect(old.paths, old.sources(), None, MIGRATION)
    assert first.digest() == second.digest()
    assert decode(Listing, json.loads(json.dumps(encode(first)))) == first


def test_late_commit_or_edit_does_not_block(pcs):  # noqa: F811
    old, new = pcs
    commit(old.root, "old work", **{"a.txt": "a\n"})
    put(old.root / "b.txt", "new on old\n")
    listing, staging = send(old, new)
    assert not plan(new, listing, staging).problems
    late = commit(new.root, "late", **{"late.txt": "l\n"})
    put(new.root / "README.md", "edited late\n")
    put(new.root / "b.txt", "in the way\n")

    notes = place_all(staging, new.paths)

    assert git(new.root, "rev-parse", "HEAD") == git(old.root, "rev-parse", "HEAD")
    assert git(new.root, "rev-parse", f"before-move-{MIGRATION}") == late
    assert any("before-move" in note.words for note in notes)
    replaced = new.paths.replaced(MIGRATION) / "signal"
    assert (replaced / "README.md").read_text() == "edited late\n"
    assert (replaced / "b.txt").read_text() == "in the way\n"
    assert (new.root / "b.txt").read_bytes() == b"new on old\n"
    said = [note.words for note in notes if note.id == "replaced"]
    assert said == [f"2 files of this PC's own were replaced; the copies are in {replaced.parent}"]


@pytest.mark.parametrize(
    ("break_it", "word"),
    [
        (lambda new: commit(new.root, "mine", **{"m": "m"}), "has commits"),
        (lambda new: put(new.root / "README.md", "changed"), "has changed files"),
    ],
)
def test_what_stops_before_ready(pcs, break_it, word):  # noqa: F811
    old, new = pcs
    listing, staging = send(old, new)
    break_it(new)
    assert any(word in problem for problem in plan(new, listing, staging).problems)


class Killed(BaseException):
    pass


WRITES = {"reset", "restore", "update-ref", "symbolic-ref", "stash", "fetch", "worktree"}


def kill_at(monkeypatch, at: int, new_root):
    """Make the n-th git command of the placing die: before it ran or after, in turn. A command
    that writes leaves the lock a killed git leaves.
    """
    seen = []
    real = subprocess.run

    def run(argv, **options):
        if argv[0] != "git":
            return real(argv, **options)
        seen.append(argv)
        if len(seen) != at:
            return real(argv, **options)
        if at % 2 == 0:
            real(argv, **options)
        if WRITES & set(argv):
            (new_root / ".git" / "index.lock").write_bytes(b"")
        raise Killed

    monkeypatch.setattr(subprocess, "run", run)


def test_git_step_repeats(pcs, monkeypatch, tmp_path):  # noqa: F811
    old, new = pcs
    tree = busy_repo(old.root)
    listing, staging = send(old, new)
    assert not plan(new, listing, staging).problems
    killed = 0
    # Kill at each command in turn, on the same PC: every rerun has to get one further.
    for at in range(1, 300):
        with monkeypatch.context() as patch:
            kill_at(patch, at, new.root)
            try:
                notes = place_all(staging, new.paths)
                break
            except Killed:
                killed += 1
    assert killed > 20
    assert git(new.root, "stash", "list") == git(old.root, "stash", "list")
    assert (new.root / "a.txt").read_bytes().replace(b"\r\n", b"\n") == b"dirty\n"
    assert not (new.root / "gone.txt").exists()
    assert (new.parent / tree.name / "w.txt").exists()
    assert (new.parent / tree.name / ".scratch" / "n.md").exists()
    assert not [note for note in notes if note.id.startswith("placed:")], notes


def test_an_existing_worktree_is_left_and_named(pcs):  # noqa: F811
    old, new = pcs
    tree = busy_repo(old.root)
    there = new.parent / tree.name
    put(there / "mine.txt", "mine")

    _, notes = move(old, new)

    assert (there / "mine.txt").read_text() == "mine"
    assert any("already there" in note.words for note in notes)
    assert (new.paths.from_old_pc).exists()
    assert git(new.root, "for-each-ref", "refs/fleet")  # its loose work is still held


@pytest.mark.parametrize("bad", ["--upload-pack=x", "a..b", "a b", "x.lock", "-d"])
def test_a_name_git_could_misread_is_refused(pcs, bad):  # noqa: F811
    from dataclasses import replace

    from signal_fleet.errors import Refused
    from signal_fleet.move import Branch

    old, new = pcs
    listing, staging = send(old, new)
    repo = listing.repos[0]
    branches = (Branch(bad, repo.main.head, None, None),)
    listing = replace(listing, repos=(replace(repo, branches=branches),))
    with pytest.raises(Refused):
        plan(new, listing, staging)


def test_a_name_differing_only_in_case_is_kept(pcs):  # noqa: F811
    old, new = pcs
    commit(old.root, "notes", **{"notes.txt": "old\n"})
    put(new.root / "Notes.TXT", "mine\n")

    move(old, new)

    kept = new.paths.replaced(MIGRATION) / "signal" / "Notes.TXT"
    mine = kept if os.name == "nt" else new.root / "Notes.TXT"
    assert mine.read_bytes() == b"mine\n"
    assert (new.root / "notes.txt").read_bytes() == b"old\n"


def test_a_file_git_cannot_read_is_left_and_named(pcs):  # noqa: F811
    old, new = pcs
    put(old.root / "fine.txt", "fine\n")
    bad = put(old.root / "locked.txt", "secret\n")
    with open(bad, "r+b") as held:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(held.fileno(), msvcrt.LK_NBLCK, 7)
            with open("\\\\?\\" + str(old.root / "nul"), "w") as file:
                file.write("stray")
        else:
            bad.chmod(0)

        listing, staging = send(old, new)

    named = sorted(Path(note.id).name for note in listing.notes if note.id.startswith("unread"))
    assert named == (["locked.txt", "nul"] if os.name == "nt" else ["locked.txt"])
    assert not plan(new, listing, staging).problems
    place_all(staging, new.paths)
    assert (new.root / "fine.txt").read_bytes() == b"fine\n"
    assert not (new.root / "locked.txt").exists()


def test_a_shallow_clone_stops_before_ready(pcs):  # noqa: F811
    old, new = pcs
    source = new_repo(old.parent / "source")
    commit(source, "one", **{"x": "1"})
    commit(source, "two", **{"x": "2"})
    shallow = old.parent / "shallow"
    git(old.parent, "clone", "-q", "--depth", "1", source.as_uri(), str(shallow))
    old.gits = [shallow]
    listing, staging = send(old, new)

    problems = plan(new, listing, staging).problems

    assert any("--unshallow" in problem for problem in problems), problems


def test_a_commit_on_the_branch_survives_a_head_that_left_it(pcs):  # noqa: F811
    old, new = pcs
    commit(old.root, "old work", **{"a.txt": "a\n"})
    listing, staging = send(old, new)
    assert not plan(new, listing, staging).problems
    late = commit(new.root, "late", **{"late.txt": "l\n"})
    git(new.root, "checkout", "-q", "--detach", "HEAD~1")

    place_all(staging, new.paths)

    assert git(new.root, "rev-parse", f"before-move-{MIGRATION}") == late
