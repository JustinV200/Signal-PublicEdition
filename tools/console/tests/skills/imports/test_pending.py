"""The quarantine: one lock keeps a record with its own files, and what this PC can't store
exactly is refused with nothing left behind."""

import os
from pathlib import Path

import pytest
from fakes.skill_imports import during, during_read, write_skill

from signal_console.skills.imports import (
    ImportRefused,
    ImportRequest,
    NameClash,
    approve,
    discard,
    import_folder,
    list_pending,
    open_review,
)
from signal_console.skills.imports import pending as pending_module
from signal_console.skills.imports.pending import PendingStore
from signal_console.skills.imports.snapshot import SkillFile, Snapshot, read_tree

WINDOWS_ONLY = pytest.mark.skipif(os.name != "nt", reason="only Windows changes these names")


def _snapshot(*paths):
    """A snapshot holding these paths, each with its own bytes."""
    files = (SkillFile(path, str(index).encode()) for index, path in enumerate(paths))
    return Snapshot(tuple(sorted(files, key=lambda file: file.path)))


def _two_imports(env):
    """An import waiting from one source, and the files a second source would bring."""
    store = env.context().pending
    first = write_skill(env.tmp / "a" / "demo", "demo")
    store.save("demo", read_tree(first), "folder first")
    newer = read_tree(write_skill(env.tmp / "b" / "demo", "demo", **{"notes.md": "other"}))
    return store, newer


def _import_newer(env, newer):
    """A second source's import, through its own store as another request would."""
    env.context().pending.save("demo", newer, "folder second", replace_waiting=True)


async def test_an_import_during_a_review_keeps_its_own_source(env, monkeypatch):
    store, newer = _two_imports(env)
    threads = during_read(monkeypatch, lambda: _import_newer(env, newer))

    store.read_for_review("demo")
    threads[0].join(5)

    record, snapshot = store.read("demo")
    assert (record.source, snapshot.digest) == ("folder second", newer.digest)


async def test_an_import_during_a_removal_is_not_deleted(env, monkeypatch):
    store, newer = _two_imports(env)
    installed = store.read("demo")[1].digest
    threads = during(monkeypatch, "remove_tree", lambda: _import_newer(env, newer))

    assert store.remove("demo", installed) is True
    threads[0].join(5)

    assert store.read("demo")[1].digest == newer.digest


@pytest.mark.parametrize(
    "paths",
    [
        pytest.param(("Sub/a.md", "sub/b.md"), marks=WINDOWS_ONLY),
        pytest.param(("Notes.md", "notes.md"), marks=WINDOWS_ONLY),
        ("a", "a/b"),
        ("same.md", "same.md"),
        pytest.param(("a/run. /b",), marks=WINDOWS_ONLY),
    ],
)
async def test_files_this_pc_cannot_keep_apart_are_refused(env, paths):
    store = env.context().pending
    store.save("demo", _snapshot("SKILL.md"), "folder first")

    with pytest.raises(ImportRefused, match="can't store"):
        store.save("demo", _snapshot(*paths), "folder second")

    assert store.read("demo")[0].source == "folder first"
    assert [p.name for p in store.root.iterdir()] == ["demo"]  # no work folder left


@pytest.mark.skipif(os.name != "nt", reason="Windows path limits")
@pytest.mark.parametrize("kind", ["file", "folder"])
async def test_a_path_too_long_for_windows_is_refused_in_words(env, kind):
    store = env.context().pending
    # Where save writes: <root>/.incoming-<16 hex>/new/skill.
    written_at = len(str(store.root / f".incoming-{'0' * 16}" / "new" / "skill"))
    # The folder case is one over the folder limit, with its file still under the file limit.
    path = "f" * 250 if kind == "file" else "d" * (248 - written_at - 1) + "/a"

    with pytest.raises(ImportRefused, match="too long"):
        store.save("demo", _snapshot(path), "folder x")

    assert list(store.root.iterdir()) == []


@pytest.mark.skipif(os.name != "nt", reason="Windows path limits")
async def test_a_path_too_long_under_the_final_name_is_refused(env):
    store = env.context().pending
    # Fits the work folder the files are written in, not the longer folder they move to.
    written_at = len(str(store.root / f".incoming-{'0' * 16}" / "new" / "skill"))

    with pytest.raises(ImportRefused, match="too long"):
        store.save("a" * 64, _snapshot("f" * (258 - written_at)), "folder x")

    assert list(store.root.iterdir()) == []


@pytest.mark.parametrize("restore_fails", [False, True])
async def test_a_swap_that_fails_never_deletes_the_waiting_import(env, monkeypatch, restore_fails):
    store, newer = _two_imports(env)
    waiting = store.read("demo")[1].digest
    real = Path.rename

    def rename(self, target):
        # The new copy can't be moved in; in the second case the old one can't go back.
        if self.name == "new" or (restore_fails and self.name.startswith(".old-")):
            raise PermissionError(13, "held")
        return real(self, target)

    monkeypatch.setattr(Path, "rename", rename)

    with pytest.raises(ImportRefused if restore_fails else PermissionError) as caught:
        store.save("demo", newer, "folder second", replace_waiting=True)

    [left] = store.root.iterdir()  # one folder: the old import, and no work folder
    assert read_tree(left / "skill").digest == waiting
    assert left.name == "demo" or (restore_fails and left.name in str(caught.value))


async def test_an_import_that_landed_after_the_first_check_is_not_replaced(env, monkeypatch):
    first = write_skill(env.tmp / "a" / "demo", "demo")
    second = write_skill(env.tmp / "b" / "demo", "demo", **{"notes.md": "other"})
    await import_folder(env.context(), first, ImportRequest())
    # As when both imports pass the "already waiting" check before either is saved.
    monkeypatch.setattr(PendingStore, "names", lambda self: [])

    with pytest.raises(NameClash):
        await import_folder(env.context(), second, ImportRequest())

    assert env.context().pending.read("demo")[0].source == f"folder {first}"


async def test_one_import_that_cannot_be_read_does_not_hide_the_rest(env, monkeypatch):
    for name in ("one", "two"):
        await import_folder(env.context(), write_skill(env.tmp / name, name), ImportRequest())
    real = pending_module.read_tree

    def locked(root):
        if root.parent.name == "one":
            raise PermissionError(13, "system words", str(root))
        return real(root)

    monkeypatch.setattr(pending_module, "read_tree", locked)
    rows = {row["name"]: row for row in await list_pending(env.context())}

    assert rows["one"]["problem"].startswith("This import can't be read: a file is open")
    assert "system words" not in rows["one"]["problem"]
    assert "problem" not in rows["two"]


@pytest.mark.parametrize("stuck", [".incoming-", ".old-"])
async def test_a_clean_up_that_fails_does_not_fail_the_save(env, monkeypatch, stuck):
    store, newer = _two_imports(env)
    real = pending_module.remove_tree

    def held(path):
        if path.name.startswith(stuck):
            raise PermissionError(13, "held")
        real(path)

    monkeypatch.setattr(pending_module, "remove_tree", held)

    store.save("demo", newer, "folder second", replace_waiting=True)

    assert store.read("demo")[1].digest == newer.digest
    assert store.names() == ["demo"]  # what is left behind is never an import


@pytest.mark.skipif(os.name != "nt", reason="only Windows refuses to move a held file's folder")
@pytest.mark.parametrize("removal", ["discard", "after approve"])
async def test_a_held_file_leaves_a_removed_import_whole(env, removal):
    source = write_skill(env.tmp / "src" / "demo", "demo", **{"docs__a.md": "a", "scripts__b": "b"})
    await import_folder(env.context(), source, ImportRequest())
    review = await open_review(env.context(), "demo")

    with open(env.tmp / "pending" / "demo" / "skill" / "scripts" / "b", "rb"):
        if removal == "discard":
            with pytest.raises(PermissionError):
                await discard(env.context(), "demo")
        else:
            assert (await approve(env.context(), "demo", review["digest"]))["installed"] is True

    assert env.context().pending.read("demo")[1].digest == review["digest"]


async def test_a_held_record_is_not_called_missing(env, monkeypatch):
    await import_folder(env.context(), write_skill(env.tmp / "one", "one"), ImportRequest())
    real = Path.read_text

    def held(self, *args, **kwargs):
        if self.name == "import.json":
            raise PermissionError(13, "held")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", held)
    [row] = await list_pending(env.context())

    assert row["problem"].startswith("This import can't be read")
