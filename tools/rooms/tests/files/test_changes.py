"""The per-path decision table."""

import hashlib

import pytest
from fakes.files_room import make_sync

from signal_rooms.files import (
    FILE_VERSION,
    FileSync,
    FileVersion,
    ManifestEntry,
    SyncRecord,
    SyncState,
    version_fields,
)
from signal_rooms.files.changes import Decision, decide_absent, decide_present
from signal_rooms.files.walk import LocalFile

LOCAL = LocalFile("a.txt", "a.txt", 1, 1, 0, False)


def _record(path="a.txt", sha="s1"):
    return SyncRecord(path, sha, 1, 1, "v1", 1)


def _version(item, sha):
    return FileVersion(item, "me", 1, "a.txt", "a.txt", sha, 1 if sha else 0, False, (),
                       "member", None)  # fmt: skip


def _entry(sha, loser=None):
    """The path's entry: `sha` current, and `loser` as a second head."""
    heads = (_version("v9", sha),) + ((_version("v8", loser),) if loser else ())
    return ManifestEntry("a.txt", heads[0], heads, loser is not None)


@pytest.mark.parametrize(
    ("record", "current", "expected"),
    [
        (_record(), _entry("s1"), Decision("touch")),
        (None, _entry("s1"), Decision("adopt", ("v9",))),
        (_record(sha="old"), _entry("s2"), Decision("post", ("v1",))),
        # The losing text put over the winner: it replaces the losing head too.
        (_record(sha="old"), _entry("s2", loser="s1"), Decision("post", ("v1", "v8"))),
        # A case-only rename; the other head with our content is replaced too.
        (_record(path="A.txt"), _entry("s1"), Decision("post", ("v1", "v9"))),
        # Made again after a delete: it replaces the delete.
        (None, _entry(None), Decision("post", ("v9",))),
        (None, None, Decision("post", ())),
    ],
)
def test_present_decisions(record, current, expected):
    assert decide_present(LOCAL, "s1", record, current) == expected


def test_absent_decisions():
    assert decide_absent(_record(), _entry("s1")) == Decision("delete", ("v1", "v9"))
    assert decide_absent(_record(), _entry(None)) == Decision("forget")


def test_a_version_placed_before_a_crash_is_not_posted_again(tmp_path):
    sync, content, folder = make_sync(tmp_path)
    (folder / "a.txt").write_bytes(b"one")
    (first,) = sync.tick(content)
    fields = version_fields("a.txt", (hashlib.sha256(b"newer").hexdigest(), 5, False), [first.hash])
    second = content.post(sync.room_id, FILE_VERSION, fields)
    (folder / "a.txt").write_bytes(b"newer")  # placed, and we died before saving the record

    state = SyncState(tmp_path / "files.json")
    again = FileSync(sync.room_id, folder, state, admission=lambda: "us")
    assert again.tick(content) == []
    assert again.state.get("a.txt").version == second.hash
