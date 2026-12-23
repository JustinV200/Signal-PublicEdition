"""Per-room settings default to safe values, round-trip, and refuse bad data."""

import contextlib
import json
import threading
from dataclasses import replace

import pytest

from signal_rooms.paths import room_state_dir
from signal_rooms.store import (
    ResetNotice,
    RoomSettings,
    StoreError,
    load_room_settings,
    save_room_settings,
    update_room_settings,
)

ROOM_ID = "ab" * 32
GOOD = RoomSettings(
    member_relay=True,
    tool_picks=("Read", "mcp__x__y"),
    approved_skills={"review": "a" * 64},
    sync_email="a@b.co",
    file_sharing="on",
)


def test_defaults_when_missing_and_round_trip(tmp_path):
    assert load_room_settings(tmp_path, ROOM_ID) == RoomSettings()
    save_room_settings(tmp_path, ROOM_ID, GOOD)
    assert load_room_settings(tmp_path, ROOM_ID) == GOOD


@pytest.mark.parametrize(
    "change",
    [
        {"tool_picks": ("bad pick",)},
        {"tool_picks": tuple(f"t{i}" for i in range(257))},
        {"tool_picks": ("a", "a")},
        {"tool_picks": ([1],)},
        {"approved_skills": {"review": "nothex"}},
        {"sync_email": "not an email"},
        {"file_sharing": "maybe"},
        {"contribute": "yes"},
        {"membership_stamp": "not a hash"},
        {"mode_stamp": 1},
        {"access_rev": True},
        {"access_rev": 2**53},
        {"reset": {"id": 1}},
        {"reset": ResetNotice(1, "mode", ())},
    ],
)
def test_save_refuses_bad_values(tmp_path, change):
    with pytest.raises(StoreError):
        save_room_settings(tmp_path, ROOM_ID, replace(GOOD, **change))
    assert not (room_state_dir(tmp_path, ROOM_ID) / "settings.json").exists()


def test_load_refuses_an_unknown_key(tmp_path):
    save_room_settings(tmp_path, ROOM_ID, GOOD)
    path = room_state_dir(tmp_path, ROOM_ID) / "settings.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**data, "extra": 1}), encoding="utf-8")
    with pytest.raises(StoreError):
        load_room_settings(tmp_path, ROOM_ID)


def test_load_refuses_version_true(tmp_path):
    save_room_settings(tmp_path, ROOM_ID, GOOD)
    path = room_state_dir(tmp_path, ROOM_ID) / "settings.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**data, "v": True}), encoding="utf-8")
    with pytest.raises(StoreError):
        load_room_settings(tmp_path, ROOM_ID)


def test_old_file_without_contribute_loads(tmp_path):
    save_room_settings(tmp_path, ROOM_ID, replace(GOOD, contribute=True))
    path = room_state_dir(tmp_path, ROOM_ID) / "settings.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data.pop("contribute") is True
    path.write_text(json.dumps(data), encoding="utf-8")
    assert load_room_settings(tmp_path, ROOM_ID) == GOOD


def test_a_file_with_the_retired_key_loads_without_it(tmp_path):
    save_room_settings(tmp_path, ROOM_ID, GOOD)
    path = room_state_dir(tmp_path, ROOM_ID) / "settings.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**data, "skills_admission": "a" * 64}), encoding="utf-8")
    assert load_room_settings(tmp_path, ROOM_ID) == GOOD
    save_room_settings(tmp_path, ROOM_ID, GOOD)
    assert "skills_admission" not in path.read_text(encoding="utf-8")


def test_concurrent_updates_both_land(tmp_path):
    inside = threading.Barrier(2, timeout=0.5)

    def pin(name):
        def change(settings):
            with contextlib.suppress(threading.BrokenBarrierError):
                inside.wait()  # both would be in here at once without the lock
            return replace(settings, approved_skills={**settings.approved_skills, name: "a" * 64})

        update_room_settings(tmp_path, ROOM_ID, change)

    threads = [threading.Thread(target=pin, args=(name,)) for name in ("one", "two")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert set(load_room_settings(tmp_path, ROOM_ID).approved_skills) == {"one", "two"}
