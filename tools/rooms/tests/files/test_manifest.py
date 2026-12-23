"""The manifest: heads, current, conflicts, and independence from input order."""

import random

from signal_rooms.files import FileVersion, build_manifest, path_key


def _v(item, path, sha, ts, base=()):
    return FileVersion(item, "ab" * 32, ts, path, path_key(path), sha, 1 if sha else 0, False,
                       tuple(base), "member", None)  # fmt: skip


def test_version_chain_and_delete():
    v1, v2 = _v("1", "a.txt", "s1", 1), _v("2", "a.txt", "s2", 2, ["1"])
    v3, v4 = _v("3", "a.txt", "s3", 3, ["2"]), _v("4", "a.txt", None, 4, ["3"])
    entry = build_manifest([v1, v2, v3])["a.txt"]
    assert entry.current == v3 and not entry.conflict
    versions = [v1, v2, v3, v4]
    expected = build_manifest(versions)
    assert expected["a.txt"].deleted
    random.Random(1).shuffle(versions)
    assert build_manifest(versions) == expected


def test_two_heads_conflict_unless_same_content():
    v1 = _v("1", "a.txt", "s1", 1)
    a, b = _v("a", "a.txt", "sa", 2, ["1"]), _v("b", "a.txt", "sb", 3, ["1"])
    entry = build_manifest([v1, a, b])["a.txt"]
    assert entry.conflict and entry.current == b
    same = _v("c", "a.txt", "sa", 3, ["1"])
    assert not build_manifest([v1, a, same])["a.txt"].conflict  # same content, so no copy


def test_case_only_rename_is_one_entry():
    manifest = build_manifest([_v("1", "a.txt", "s", 1), _v("2", "A.txt", "s", 2, ["1"])])
    assert len(manifest) == 1 and manifest["a.txt"].current.path == "A.txt"
