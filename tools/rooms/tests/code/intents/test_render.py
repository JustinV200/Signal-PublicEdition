"""write_member_logs: one fingerprint-named log per member, ordered, deterministic, contained."""

from signal_rooms.code.intents import IntentRecord, write_member_logs
from signal_rooms.identity import fingerprint

FIELDS = {"intent": "start", "repo": "a" * 16, "branch": "main", "paths": ["x"], "task": "t"}


def test_write_member_logs(tmp_path):
    room = tmp_path / "room"
    one, two = "11" * 32, "22" * 32
    records = [
        IntentRecord(one, "bb" * 32, 3600, FIELDS),
        IntentRecord(one, "aa" * 32, 0, FIELDS),
        IntentRecord(two, "cc" * 32, 5, {"intent": "end", "start": "bb" * 32}),
    ]
    paths = write_member_logs(room, records)
    first = room / "intents" / f"{fingerprint(bytes.fromhex(one))}.log"
    assert first in paths and len(paths) == 2
    lines = first.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("1970-01-01T00:00:00Z start aaaaaaaaaaaa")
    assert lines[1].startswith("1970-01-01T01:00:00Z start bbbbbbbbbbbb")
    before = first.read_bytes()
    write_member_logs(room, records)
    assert first.read_bytes() == before
    assert {p.name for p in tmp_path.rglob("*")} == {
        "room",
        "intents",
        *(p.name for p in paths),
    }
