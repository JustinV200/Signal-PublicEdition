"""The named managers' file: the rules a save follows, and what a damaged file allows."""

from datetime import datetime

import pytest

from signal_console.named_managers import (
    ManagerError,
    ManagerRefused,
    delete_manager,
    has_last_good,
    read_managers,
    restore_last_good,
    save_manager,
)

FIELDS = {"name": "Desk", "model": None, "repo": None, "instructions": ""}


@pytest.fixture
def path(tmp_path):
    return tmp_path / "named-managers.json"


@pytest.fixture
def lock(tmp_path):
    return tmp_path / "named-managers.lock"


def test_save_adds_trims_replaces_and_deletes(path, lock):
    added = save_manager(path, FIELDS | {"name": "  Desk  ", "model": "opus"}, lock=lock)
    assert added["name"] == "Desk" and len(added["id"]) == 8
    other = save_manager(path, FIELDS | {"name": "Lab", "model": "local/a b.gguf"}, lock=lock)
    changed = save_manager(path, FIELDS | {"id": added["id"], "name": "DESK"}, lock=lock)
    assert read_managers(path) == [changed, other]
    delete_manager(path, added["id"], lock=lock)
    assert read_managers(path) == [other]


@pytest.mark.parametrize(
    "fields",
    [
        {"name": ""},
        {"name": "   "},
        {"name": "a\nb"},
        {"name": "a\u202eb"},
        {"name": "x" * 61},
        {"name": 5},
        {"model": "gpt-9"},
        {"model": "local/a\nb"},
        {"repo": ""},
        {"repo": 3},
        {"instructions": None},
        {"instructions": "x" * 8001},
        {"instructions": "a\x00b"},
        {"instructions": "\ud800"},
        {"extra": 1},
    ],
)
def test_bad_values_are_refused_and_nothing_is_written(path, lock, fields):
    with pytest.raises(ManagerError):
        save_manager(path, FIELDS | fields, lock=lock)
    assert not path.exists()


def test_names_are_unique_ids_known_and_the_list_bounded(path, lock):
    first = save_manager(path, FIELDS, lock=lock)
    for refused in ({"name": "dESK"}, {"id": "00000000", "name": "New"}):
        with pytest.raises(ManagerRefused):
            save_manager(path, FIELDS | refused, lock=lock)
    with pytest.raises(ManagerRefused):
        delete_manager(path, "00000000", lock=lock)
    for number in range(19):
        save_manager(path, FIELDS | {"name": f"m{number}"}, lock=lock)
    with pytest.raises(ManagerRefused):
        save_manager(path, FIELDS | {"name": "one too many"}, lock=lock)
    save_manager(path, FIELDS | {"id": first["id"]}, lock=lock)  # a full list still edits
    with pytest.raises(ManagerRefused):
        restore_last_good(path, lock=lock)  # nothing is damaged


@pytest.mark.parametrize(
    "damage",
    [
        "not json",
        "[]",
        '{"version": 2, "managers": []}',
        '{"version": 1, "managers": [{"id": "x"}]}',
    ],
)
def test_a_damaged_file_is_kept_until_restored_with_the_same_ids(path, lock, damage):
    saved = save_manager(path, FIELDS, lock=lock)
    path.write_text(damage, encoding="utf-8")
    with pytest.raises(ManagerRefused):
        save_manager(path, FIELDS | {"name": "Other"}, lock=lock)
    with pytest.raises(ManagerRefused):
        delete_manager(path, saved["id"], lock=lock)
    assert path.read_text(encoding="utf-8") == damage and has_last_good(path)
    assert restore_last_good(path, lock=lock, clock=lambda: datetime(2026, 1, 2)) is True
    assert read_managers(path) == [saved]
    aside = path.with_name("named-managers.unreadable-2026-01-02-000000.json")
    assert aside.read_text(encoding="utf-8") == damage


def test_without_a_last_good_copy_restore_starts_empty(path, lock):
    path.write_text("{", encoding="utf-8")
    assert not has_last_good(path)
    assert restore_last_good(path, lock=lock) is False
    assert read_managers(path) == []
