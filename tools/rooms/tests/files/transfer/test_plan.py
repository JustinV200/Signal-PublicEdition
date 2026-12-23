"""The plan: which step each path needs, and the order they run in."""

import pytest

from signal_rooms.files import FileVersion, SyncRecord, build_manifest
from signal_rooms.files.transfer.plan import plan_room

S1, S2, S3 = "11" * 32, "22" * 32, "33" * 32


def ver(item, path, sha, ts, base=(), size=10):
    """A FileVersion (sha None is a tombstone)."""
    return FileVersion(
        item, "ab" * 32, ts, path, path.casefold(), sha, size, False, tuple(base), "member", None
    )


def rec(path, sha, version):
    return SyncRecord(path, sha, 10, 1, version, 1)


def actions(versions, records):
    manifest = build_manifest(versions)
    steps = plan_room(manifest, {r.path.casefold(): r for r in records})
    return [s.action for s in steps]


CASES = {
    "no record places": ([ver("a", "x", S1, 1)], [], ["place"]),
    "same copy does nothing": ([ver("a", "x", S1, 1)], [rec("x", S1, "a")], []),
    "folder spelled differently on disk: no rename every tick": (
        [ver("a", "docs/x", S1, 1)],
        [rec("Docs/x", S1, "a")],
        [],
    ),
    "case-only rename": ([ver("b", "X", S1, 2, ["a"])], [rec("x", S1, "a")], ["rename"]),
    "same content other item repoints": ([ver("b", "x", S1, 2)], [rec("x", S1, "a")], ["repoint"]),
    "newer content places": ([ver("b", "x", S2, 2, ["a"])], [rec("x", S1, "a")], ["place"]),
    "the winner's content: repoint, and place the loser's copy": (
        [ver("b", "x", S1, 3), ver("c", "x", S2, 2)],
        [rec("x", S1, "a")],
        ["repoint", "place"],
    ),
    "tombstone with record removes": (
        [ver("a", "x", S1, 1), ver("b", "x", None, 2, ["a"], 0)],
        [rec("x", S1, "a")],
        ["remove"],
    ),
    "tombstone without record": ([ver("b", "x", None, 2, [], 0)], [], []),
    "conflict holding the losing side: copy and winner": (
        [ver("b", "x", S1, 3), ver("c", "x", S2, 2)],
        [rec("x", S2, "c")],
        ["place", "place"],
    ),
    "a delete beside our edit leaves our side": (
        [ver("b", "x", None, 3, [], 0), ver("c", "x", S2, 2)],
        [rec("x", S2, "c")],
        [],
    ),
    "conflict holding neither": (
        [ver("b", "x", S1, 3), ver("c", "x", S2, 2)],
        [rec("x", S3, "z")],
        ["place", "place"],
    ),
}


@pytest.mark.parametrize("name", CASES)
def test_plan_table(name):
    versions, records, expected = CASES[name]
    assert actions(versions, records) == expected


def test_plan_order():
    versions = [
        ver("r", "ren", S1, 2, ["r0"]),
        ver("p", "rep", S1, 2),
        ver("b", "big", S2, 1, size=900),
        ver("s", "small", S3, 1, size=5),
        ver("d0", "del", S1, 1),
        ver("d", "del", None, 2, ["d0"], 0),
    ]
    records = [rec("REN", S1, "r0"), rec("rep", S1, "old"), rec("del", S1, "d0")]
    steps = plan_room(build_manifest(versions), {r.path.casefold(): r for r in records})
    assert [(s.action, s.key) for s in steps] == [
        ("rename", "ren"),
        ("repoint", "rep"),
        ("place", "small"),
        ("place", "big"),
        ("remove", "del"),
    ]


def test_copies_are_placed_first_and_a_retired_one_removed():
    versions = [ver("b", "x", S1, 3, size=1), ver("c", "x", S2, 2, size=900)]
    manifest = build_manifest(versions)
    records = {"old": rec("old", S3, "z")}
    steps = plan_room(manifest, records, frozenset({"old"}))
    assert [(s.action, manifest[s.key].copy_of if s.key in manifest else None) for s in steps] == [
        ("place", "x"),  # though it is the bigger file
        ("place", None),
        ("remove", None),
    ]
