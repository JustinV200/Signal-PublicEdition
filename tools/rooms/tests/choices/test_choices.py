"""Reading and changing choices: what a reset keeps, the notice, the rev, races and damage."""

import json
import threading
from dataclasses import replace

import pytest
from fakes.agreed_room import engine_for
from fakes.fake_rules import DagBuilder
from fakes.rules_script import NODE, OWNER, RECOVERY, recovery_key
from fakes.sync_room import RoomLog, new_signer, register

from signal_rooms.choices import (
    OUT,
    Agreement,
    agreed,
    change_choices,
    mark_seen,
    read_choices,
    read_notice,
    service,
)
from signal_rooms.choices.agreement import agreement_of
from signal_rooms.paths import room_state_dir
from signal_rooms.store import load_room_settings, room_settings, update_room_settings
from signal_rooms.sync import OpenRoom

ROOM = "ab" * 32
HERE = Agreement("a" * 64, "b" * 64)
NEW_MODE = Agreement("a" * 64, "c" * 64)
REJOINED = Agreement("d" * 64, "e" * 64)


@pytest.fixture(autouse=True)
def fast_writes(monkeypatch):
    """An atomic owner-only write runs icacls, too slow for this many."""

    def write(path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    monkeypatch.setattr(room_settings, "write_json_atomic", write)


def choose(state_dir, agreement=HERE, **values):
    return change_choices(state_dir, ROOM, agreement, lambda s: replace(s, **values))


def turn_off(state_dir, **values):
    update_room_settings(state_dir, ROOM, lambda s: replace(s, **values))


@pytest.mark.parametrize("agreement", [NEW_MODE, REJOINED, OUT])
@pytest.mark.parametrize(
    ("sharing", "contribute", "kept_contribute"),
    [("off", False, False), ("ask", None, None), ("off", True, False)],
)
def test_a_reset_keeps_refusals(tmp_path, agreement, sharing, contribute, kept_contribute):
    choose(tmp_path, file_sharing=sharing, contribute=contribute, sync_email="a@b.co")
    got = read_choices(tmp_path, ROOM, agreement)
    assert (got.file_sharing, got.sync_email) == (sharing, "a@b.co")
    # A new mode alone leaves what follows the membership.
    assert got.contribute is (contribute if agreement == NEW_MODE else kept_contribute)


def test_a_reset_is_told_once(tmp_path):
    choose(tmp_path, tool_picks=("Read",), member_relay=True)
    first = read_notice(tmp_path, ROOM, NEW_MODE)
    assert (first["why"], first["dropped"]) == ("mode", ["tool_picks"])
    assert first["text"] == (
        "Your place or mode in this room changed since you chose these, so they are off again: "
        "the tools you allowed. Choose them again if you still want them."
    )
    choose(tmp_path, NEW_MODE, room_full_auto=True)
    merged = read_notice(tmp_path, ROOM, REJOINED)
    assert merged["why"] == "membership"
    assert merged["dropped"] == ["member_relay", "tool_picks", "room_full_auto"]
    choose(tmp_path, REJOINED, member_relay=True)
    again = read_notice(tmp_path, ROOM, REJOINED)
    assert again["dropped"] == ["tool_picks", "room_full_auto"]
    mark_seen(tmp_path, ROOM, first["id"])
    assert read_notice(tmp_path, ROOM, REJOINED) == again
    mark_seen(tmp_path, ROOM, again["id"])
    assert read_notice(tmp_path, ROOM, REJOINED) is None


@pytest.mark.parametrize("clock_set_back", [False, True])
def test_rev_never_repeats(tmp_path, monkeypatch, clock_set_back):
    revs = [read_choices(tmp_path, ROOM, HERE).access_rev]
    if clock_set_back:
        monkeypatch.setattr(service.time, "time", lambda: 0.0)
    revs += [read_choices(tmp_path, ROOM, now).access_rev for now in (NEW_MODE, OUT, REJOINED)]
    assert revs[0] > 0 and revs == sorted(set(revs))


def test_turning_off_during_a_read_stays_off(tmp_path, monkeypatch):
    choose(tmp_path, file_sharing="on")
    real = service.update_room_settings

    def turned_off_first(state_dir, room_id, change):
        turn_off(state_dir, file_sharing="off")  # between the judging and the write
        return real(state_dir, room_id, change)

    monkeypatch.setattr(service, "update_room_settings", turned_off_first)
    assert read_choices(tmp_path, ROOM, NEW_MODE).file_sharing == "off"
    assert load_room_settings(tmp_path, ROOM).file_sharing == "off"


def test_a_reset_that_cannot_be_saved_still_reads_off(tmp_path, monkeypatch):
    choose(tmp_path, member_relay=True)

    def full_disk(*_):
        raise OSError("disk full")

    monkeypatch.setattr(service, "update_room_settings", full_disk)
    assert read_choices(tmp_path, ROOM, REJOINED).member_relay is False
    assert load_room_settings(tmp_path, ROOM).member_relay is True


def test_the_room_stays_locked_until_the_choice_is_saved():
    dag = DagBuilder()
    dag.add(OWNER, "create", None, name="R", mode="secure", endpoint=NODE,
            recovery_key=recovery_key(RECOVERY))  # fmt: skip
    engine = engine_for(dag.verified(), OWNER)
    lock = engine.rooms["room"].lock

    def another_thread_gets_it() -> bool:
        got = []

        def try_lock() -> None:
            got.append(lock.acquire(timeout=0.1))
            if got[0]:
                lock.release()

        thread = threading.Thread(target=try_lock)
        thread.start()
        thread.join()
        return got[0]

    with agreed(engine, "room") as agreement:
        assert agreement not in (None, OUT) and not another_thread_gets_it()
    assert another_thread_gets_it()


def test_a_damaged_log_file_only_pauses(tmp_path):
    owner, us = new_signer(1), new_signer(2)
    log = RoomLog(owner)
    log.join(us, [owner])
    state_dir = tmp_path / "state"
    entry = register(state_dir, tmp_path / "home", log, log.records())

    def opened() -> OpenRoom:
        room = OpenRoom(entry, us.pub)
        room.load()
        return room

    def engine_over(room: OpenRoom):
        return type("Engine", (), {"rooms": {entry.room_id: room}, "own_node": us.node})

    def read(room: OpenRoom):
        with agreed(engine_over(room), entry.room_id) as agreement:
            return read_choices(state_dir, entry.room_id, agreement)

    room = opened()
    change_choices(
        state_dir, entry.room_id, agreement_of(engine_over(room), entry.room_id),
        lambda s: replace(s, member_relay=True),
    )  # fmt: skip
    settings = room_state_dir(state_dir, entry.room_id) / "settings.json"
    saved = settings.read_bytes()
    admitted_by = room.view.current().admitted[us.pub]
    (tmp_path / "home" / log.name / "log" / f"{admitted_by}.json").write_text("{", "utf-8")
    damaged = opened()
    assert read(damaged).member_relay is False
    assert settings.read_bytes() == saved
    damaged.append(log.records()[-2])  # a member sends the join request again
    assert read(damaged).member_relay is True
