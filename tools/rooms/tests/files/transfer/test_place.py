"""Placing files: atomic, link-safe, never over a local edit, recorded as spelled on disk."""

import os
import time
from functools import partial

import pytest
from fakes.files_room import make_dir_link, settle
from fakes.transfer_env import edit_after, sha_of

from signal_rooms.files import SyncState, path_key
from signal_rooms.files.conflicts import copy_path
from signal_rooms.files.conflicts import replaced as replaced_module
from signal_rooms.files.transfer import PlaceRefused, remove_old_temps
from signal_rooms.files.transfer import place as place_module
from signal_rooms.files.transfer.place import place_version, remove_path, rename_in_place, repoint

DATA = b"hello room"


def test_place_then_scan_posts_nothing(env):
    version = env.post("docs/a.txt", DATA)
    place_version(env.sync, env.content, version, env.part(DATA))
    assert (env.folder / "docs/a.txt").read_bytes() == DATA
    record = env.sync.state.get(version.key)
    assert (record.sha256, record.version) == (sha_of(DATA), version.item)
    assert settle(env.sync, env.content) == []
    reloaded = SyncState(env.tmp / "files.json")
    reloaded.load()  # a real nanosecond mtime is past 2^53 and must still load
    assert reloaded.get(version.key) == record


# Each step gives (version, run, the call after which the file is where it will be recorded).
def _place_step(env):
    version = env.post("a.txt", DATA)
    part = env.part(DATA)
    run = partial(place_version, env.sync, env.content, version, part)
    return version, run, (place_module.os, "replace")


def _rename_step(env):
    first = env.put("a.txt", DATA)
    version = env.post("A.txt", DATA, (first.item,))
    run = partial(rename_in_place, env.sync, env.content, version)
    return version, run, (place_module.os, "rename")


def _repoint_step(env):
    first = env.put("a.txt", DATA)
    version = env.post("a.txt", DATA, (first.item,))
    run = partial(repoint, env.sync, env.content, version)
    return version, run, (place_module, "_check_clear")


@pytest.mark.parametrize("step", [_place_step, _rename_step, _repoint_step])
def test_edit_right_after_a_step_is_posted(env, monkeypatch, step):
    """Regression: the record took an lstat from after the step, so an edit made in between was
    never posted, was served under the room's sha and was overwritten by the next version."""
    version, run, (owner, name) = step(env)
    edit = b"my own edit, made just after"
    edit_after(monkeypatch, owner, name, env.folder / version.path, edit)
    run()
    (posted,) = [item for _ in range(3) for item in env.sync.tick(env.content)]
    record = env.sync.state.get(version.key)
    assert (record.sha256, record.version) == (sha_of(edit), posted.hash)
    assert env.sync.manifest(env.content)[version.key].current.item == posted.hash


@pytest.mark.parametrize(
    "hooked, changed, left",
    [
        # The target is edited while a big file is still copying.
        ("copy_verified", "a.txt", b"my own edit"),
        # The temp is changed after its stat was taken.
        ("safe_room_path", ".signal-part-*", DATA),
    ],
)
def test_change_during_a_place_is_not_swapped_in(env, monkeypatch, hooked, changed, left):
    """Regression (the target): it was checked only before the copy, so that edit was lost."""
    first = env.put("a.txt", DATA)
    version = env.post("a.txt", b"their edit", (first.item,))
    real = getattr(place_module, hooked)

    def change_then_call(*args):
        next(env.folder.glob(changed)).write_bytes(b"my own edit")
        return real(*args)

    monkeypatch.setattr(place_module, hooked, change_then_call)
    with pytest.raises(PlaceRefused):
        place_version(env.sync, env.content, version, env.part(b"their edit"))
    assert (env.folder / "a.txt").read_bytes() == left


def test_old_temps_are_removed_and_nothing_else(env):
    outside = env.tmp / "outside"
    outside.mkdir()
    (env.folder / "docs").mkdir()
    temp = ".signal-part-0123456789abcdef"
    old = [env.folder / temp, env.folder / "docs" / temp]
    kept_old = [env.folder / ".signal-part-my-notes", outside / temp]  # not ours; behind a link
    fresh = env.folder / ".signal-part-fedcba9876543210"
    two_days_ago = time.time() - 2 * 24 * 3600
    for path in [*old, *kept_old]:
        path.write_bytes(b"x")
        os.utime(path, (two_days_ago, two_days_ago))
    fresh.write_bytes(b"x")
    make_dir_link(outside, env.folder / "link")
    remove_old_temps(env.folder)
    assert [path.exists() for path in [*old, *kept_old, fresh]] == [False, False, True, True, True]


def _link_parent(env):
    outside = env.tmp / "outside"
    outside.mkdir()
    make_dir_link(outside, env.folder / "docs")
    return env.post("docs/a.txt", DATA), DATA


def _file_parent(env):
    (env.folder / "docs").write_bytes(b"i am a file")
    return env.post("docs/a.txt", DATA), DATA


def _folder_target(env):
    (env.folder / "a.txt" / "sub").mkdir(parents=True)  # it holds something
    return env.post("a.txt", DATA), DATA


def _local_edit(env):
    first = env.put("a.txt", DATA)
    (env.folder / "a.txt").write_bytes(b"my own edit, longer")
    return env.post("a.txt", b"their edit", (first.item,)), b"their edit"


def _unrecorded_file(env):
    (env.folder / "a.txt").write_bytes(b"already here")
    return env.post("a.txt", DATA), DATA


def _bad_bytes(env):
    return env.post("a.txt", DATA), b"not the bytes it says"


@pytest.mark.parametrize(
    "setup", [_link_parent, _file_parent, _folder_target, _local_edit, _unrecorded_file, _bad_bytes]
)
def test_place_refusals(env, setup):
    version, data = setup(env)
    target = env.folder / version.path
    before = target.read_bytes() if target.is_file() else None
    with pytest.raises(PlaceRefused):
        place_version(env.sync, env.content, version, env.part(data))
    assert (target.read_bytes() if target.is_file() else None) == before
    assert not list(env.tmp.rglob(".signal-part-*"))
    assert not list((env.tmp / "outside").glob("*"))  # nothing written through a link


def test_case_mismatch_records_disk_path(env):
    """Regression: a version `docs/x.txt` in an existing `Docs/` is recorded as `Docs/x.txt`."""
    (env.folder / "Docs").mkdir()
    version = env.post("docs/x.txt", DATA)
    place_version(env.sync, env.content, version, env.part(DATA))
    assert env.sync.state.get(version.key).path == "Docs/x.txt"
    assert (env.folder / "Docs" / "x.txt").read_bytes() == DATA
    assert settle(env.sync, env.content) == []


def test_rename_never_replaces_another_file(env, monkeypatch):
    """Regression: on a case-sensitive disk `A.txt` can be an untracked file next to `a.txt`."""
    first = env.put("a.txt", DATA)
    renamed = env.post("A.txt", DATA, (first.item,))
    if not (env.folder / "A.txt").exists():  # case-sensitive disk: make the other file
        (env.folder / "A.txt").write_bytes(b"someone else's file")
    # On a case-insensitive disk both names are one file, so pretend they are two.
    monkeypatch.setattr(place_module.os.path, "samestat", lambda a, b: False)
    with pytest.raises(PlaceRefused):
        rename_in_place(env.sync, env.content, renamed)
    assert (env.folder / "a.txt").read_bytes() == DATA


def test_remove_only_when_unchanged(env):
    first = env.put("a.txt", DATA)
    env.tombstone("a.txt", (first.item,))
    remove_path(env.sync, env.content, first.key)
    assert not (env.folder / "a.txt").exists() and env.sync.state.get(first.key) is None

    second = env.put("b.txt", DATA)
    env.tombstone("b.txt", (second.item,))
    (env.folder / "b.txt").write_bytes(b"edited after the delete")
    with pytest.raises(PlaceRefused):
        remove_path(env.sync, env.content, path_key("b.txt"))
    assert (env.folder / "b.txt").read_bytes() == b"edited after the delete"


def test_an_empty_folder_gives_way_to_a_new_file_and_a_full_one_does_not(env):
    version, part = env.post("x", b"now a file"), env.part(b"now a file")
    (env.folder / "x").mkdir()
    (env.folder / "x" / "kept.txt").write_bytes(b"mine")
    with pytest.raises(PlaceRefused, match="folder is in the way"):
        place_version(env.sync, env.content, version, part)
    (env.folder / "x" / "kept.txt").unlink()
    place_version(env.sync, env.content, version, part)
    assert (env.folder / "x").read_bytes() == b"now a file"


def _two_sides(env, theirs: str):
    """We hold `mine` of a.txt; `theirs` ("edit" or "delete") made at the same time wins."""
    first = env.put("a.txt", b"one")
    mine = env.put("a.txt", b"mine", (first.item,))
    if theirs == "edit":
        winner = env.post("a.txt", b"theirs", (first.item,))  # posted later, so it wins
        return mine, winner
    seen = env.post("a.txt", b"theirs", (first.item,))
    env.tombstone("a.txt", (seen.item,))  # deleting a newer version than ours
    return mine, None


@pytest.mark.parametrize("theirs", ["edit", "delete"])
def test_our_losing_bytes_stay_until_their_copy_is_here(env, theirs):
    mine, winner = _two_sides(env, theirs)
    if winner:
        step = partial(place_version, env.sync, env.content, winner, env.part(b"theirs"))
    else:
        step = partial(remove_path, env.sync, env.content, mine.key)
    with pytest.raises(PlaceRefused, match="keeping the other version"):
        step()
    assert (env.folder / "a.txt").read_bytes() == b"mine"

    manifest = env.sync.manifest(env.content)
    (copy,) = [e.current for e in manifest.values() if e.copy_of and e.current.item == mine.item]
    place_version(env.sync, env.content, copy, env.part(b"mine"))
    step()
    assert (env.folder / copy.path).read_bytes() == b"mine"
    assert (env.folder / "a.txt").exists() == bool(winner)


def _retired_copy(env):
    """We hold the conflict copy of a version whose author has since made a newer one."""
    first = env.post("a.txt", b"one")
    loser = env.post("a.txt", b"loser", (first.item,))
    env.post("a.txt", b"winner", (first.item,))
    (copy,) = [e.current for e in env.sync.manifest(env.content).values() if e.copy_of]
    place_version(env.sync, env.content, copy, env.part(b"loser"))
    assert copy.path == copy_path(loser)
    env.post("a.txt", b"newer", (loser.item,))
    return copy


@pytest.mark.parametrize("state", ["untouched", "edited", "room not loaded"])
def test_a_retired_copy_goes_only_when_untouched(env, state):
    copy = _retired_copy(env)
    if state == "edited":
        (env.folder / copy.path).write_bytes(b"my notes")
    if state == "room not loaded":
        env.content.accepted = lambda *args: []
    if state == "untouched":
        remove_path(env.sync, env.content, copy.key)
        assert not (env.folder / copy.path).exists()
    else:
        with pytest.raises(PlaceRefused):
            remove_path(env.sync, env.content, copy.key)
        assert (env.folder / copy.path).exists()


@pytest.mark.parametrize("can_keep", [True, False])
def test_the_replaced_file_is_kept(env, monkeypatch, can_keep):
    first = env.put("a.txt", b"old text")
    newer = env.post("a.txt", DATA, (first.item,))
    if not can_keep:

        def fail(*args):
            raise OSError("no")

        monkeypatch.setattr(replaced_module.os, "link", fail)
        monkeypatch.setattr(replaced_module.shutil, "copy2", fail)
    place_version(env.sync, env.content, newer, env.part(DATA))
    assert (env.folder / "a.txt").read_bytes() == DATA
    kept = [path.read_bytes() for path in env.sync.state.folder.glob("replaced/*/a.txt")]
    assert kept == ([b"old text"] if can_keep else [])
