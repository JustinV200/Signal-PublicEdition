"""The rooms rules: keys never come back on another PC, and nothing of rooms goes back live."""

import pytest
from support.pc import tree, write

from signal_backup.restore import Options, job, run_restore


def _other_pc(pc, monkeypatch):
    monkeypatch.setattr(job, "pc_id", lambda home: "f" * 16)


def _moved_here(pc, monkeypatch):
    write(pc.rooms_state / "identity.moved.json", "moved")


def _moved_later(pc, monkeypatch):
    """Moved after the snapshot that gets restored: only a later, partial one knows."""
    moved = write(pc.rooms_state / "identity.moved.json", "moved")
    pc.restic.missing = ("locked",)
    pc.later(days=1)
    pc.run()
    moved.unlink()


def _restored(pc) -> set[str]:
    """The rooms files in the one restore folder, by the names the tests use."""
    [out] = pc.paths.restored_dir.iterdir()
    assert not any("identity.moved" in name for name in tree(out))
    places = {
        "identity": out / "signal" / "tools" / "rooms" / ".state" / "identity.json",
        "state": out / "signal" / "tools" / "rooms" / ".state" / "rooms.json",
        "folder": out / "rooms-folders" / "club" / "minutes.txt",
        "key": out / "signal-keys" / "rooms.key",
    }
    return {name for name, path in places.items() if path.is_file()}


@pytest.mark.parametrize(
    "setup, expected",
    [
        (None, {"state", "folder"}),
        (_other_pc, {"folder"}),
    ],
)
def test_rooms_rules_to_a_folder(rooms_pc, monkeypatch, setup, expected):
    if setup:
        setup(rooms_pc, monkeypatch)

    run_restore(rooms_pc.paths, Options(), say=lambda line: None)

    assert _restored(rooms_pc) == expected


@pytest.mark.parametrize(
    "setup, side_folder, words",
    [
        (None, {"identity", "state", "folder", "key"}, "Don't put it back yet"),
        (_other_pc, set(), "from another PC"),
        (_moved_here, set(), "moved to another PC"),
        (_moved_later, set(), "moved to another PC"),
    ],
)
def test_in_place_never_puts_rooms_data_back(rooms_pc, monkeypatch, setup, side_folder, words):
    note = rooms_pc.paths.repo_root / "life" / "notes.md"
    for path in [*rooms_pc.live.values(), note]:
        path.unlink()
    hold = rooms_pc.rooms_state / "restore-hold.json"
    hold.unlink()
    if setup:
        setup(rooms_pc, monkeypatch)
    said = []

    # The newest complete snapshot is the first one, also in the moved-later case.
    run_restore(rooms_pc.paths, Options(in_place=True), say=said.append)

    assert note.is_file()  # everything else is put back
    assert not any(path.exists() for path in rooms_pc.live.values()) and not hold.exists()
    assert _restored(rooms_pc) == side_folder & set(rooms_pc.live)
    assert any(words in line for line in said)
