"""Tests for the log store: round trip with a fork, duplicates, refusals, tampered files."""

import json

import pytest
from fakes.stub_records import stub_record, stub_verify

from signal_rooms.log import LogStore, LogStoreError

AUTHOR = "ab" * 32
KEY = "cd" * 32
NODE = "ef" * 32
RKEY = {"alg": "ed25519", "v": 1, "public_key": KEY}


def create_record():
    body = {
        "room": None,
        "parent": None,
        "seq": 1,
        "ts": 1,
        "op": "create",
        "name": "T",
        "mode": "secure",
        "recovery_key": RKEY,
        "endpoint": NODE,
    }
    return stub_record(AUTHOR, body)


def child(room, parent, op="promote", seq=2, **fields):
    body = {"room": room, "parent": parent, "seq": seq, "ts": 2, "op": op}
    return stub_record(AUTHOR, body | ({"member": KEY} if op == "promote" else fields))


def make_fork(tmp_path):
    """A store holding create, two children of create and one grandchild."""
    root = stub_verify(create_record()).hash
    store = LogStore(tmp_path / "log", root, stub_verify)
    first = child(root, root, member=KEY)
    second = child(root, root, op="demote", member=KEY)
    grand = child(root, stub_verify(first).hash, seq=3)
    records = [create_record(), first, second, grand]
    for record in records:
        assert store.add(record) == "added"
    return root, store, records


def test_round_trip_keeps_forks_and_survives_reload(tmp_path):
    root, store, records = make_fork(tmp_path)
    reloaded = LogStore(tmp_path / "log", root, stub_verify)
    assert reloaded.load() == []
    for other in (store, reloaded):
        assert other.hashes() == store.hashes() and len(other.hashes()) == 4
        assert len(other.children(root)) == 2
        assert other.missing() == []
        assert len(other.heads()) == 2  # the fork's loser and the grandchild
    orphan = child(root, "9" * 64, seq=5)
    reloaded.add(orphan)
    assert reloaded.missing() == ["9" * 64]


def test_duplicate_is_ignored(tmp_path):
    _, store, records = make_fork(tmp_path)
    assert store.add(records[0]) == "duplicate"
    assert len(list((tmp_path / "log").glob("*.json"))) == 4


def _refused_cases(root):
    other = create_record()["body"] | {"name": "Other"}
    return {
        "bad sig": {**create_record(), "sig": "0" * 64},
        "bad schema": child(root, root, op="approve", request="nothex"),
        "wrong room": child("8" * 64, root, member=KEY),
        "other create": stub_record(AUTHOR, other),
        "wrong kind": stub_record(AUTHOR, create_record()["body"], kind="room_item"),
    }


@pytest.mark.parametrize(
    "case", ["bad sig", "bad schema", "wrong room", "other create", "wrong kind"]
)
def test_refused_records_write_nothing(tmp_path, case):
    root = stub_verify(create_record()).hash
    store = LogStore(tmp_path / "log", root, stub_verify)
    with pytest.raises(LogStoreError):
        store.add(_refused_cases(root)[case])
    assert not (tmp_path / "log").exists() and store.hashes() == []


def test_tampered_or_renamed_files_are_skipped_on_load(tmp_path):
    root, store, _ = make_fork(tmp_path)
    log_dir = tmp_path / "log"
    names = sorted(p.name for p in log_dir.glob("*.json") if p.stem != root)
    tampered, renamed = log_dir / names[0], log_dir / names[1]
    data = json.loads(tampered.read_text())
    data["body"]["seq"] = 99
    tampered.write_text(json.dumps(data))
    (log_dir / ("6" * 64 + ".json")).write_text("[" * 100000)  # deep JSON, under the size cap
    renamed.rename(log_dir / ("7" * 64 + ".json"))
    fresh = LogStore(log_dir, root, stub_verify)
    skipped = fresh.load()
    assert len(skipped) == 3 and len(fresh.hashes()) == 2
