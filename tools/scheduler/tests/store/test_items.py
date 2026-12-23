"""The item store: a round trip through add, edit, pause and delete, and the writer lock."""

import threading
import time
from datetime import datetime
from pathlib import Path

import pytest

from signal_scheduler.store import ItemStore, UnknownItemError, file_lock

NOW = datetime(2026, 12, 15, 12, 0).astimezone()
FIELDS = {
    "trigger": {"kind": "time", "schedule": "daily", "time": "08:00"},
    "action": {"kind": "prompt_main", "prompt": "brief me"},
    "owner": "owner",
}


def _accept(merged: dict) -> dict:
    return merged


def test_round_trip(tmp_path: Path) -> None:
    store = ItemStore(tmp_path)
    added = store.add(FIELDS, "main", NOW)

    # A fresh store reads what the first wrote.
    assert ItemStore(tmp_path).get(added["id"]) == added
    assert added["created_by"] == "main" and added["paused"] is False

    edited = store.edit(added["id"], {"name": "Brief", "owner": None}, NOW, _accept)
    assert edited["name"] == "Brief" and "owner" not in edited
    assert edited["created_by"] == "main"

    assert store.set_paused(added["id"], True, NOW)["paused"] is True
    assert ItemStore(tmp_path).get(added["id"])["paused"] is True

    store.delete(added["id"])
    assert store.load() == []
    with pytest.raises(UnknownItemError):
        store.delete(added["id"])


def test_second_writer_waits_for_the_lock(tmp_path: Path) -> None:
    store = ItemStore(tmp_path)
    added: list[dict] = []
    writer = threading.Thread(target=lambda: added.append(store.add(FIELDS, "main", NOW)))

    with file_lock(store.lock_file):
        writer.start()
        time.sleep(0.3)
        # Still waiting: nothing written while the first writer holds the lock.
        assert writer.is_alive()
        assert store.load() == []
    writer.join(timeout=5)

    assert [item["id"] for item in store.load()] == [added[0]["id"]]
