"""The conflict rule: who wins a path, the copies of the losers, and that order doesn't matter."""

import random

import pytest

from signal_rooms.files import FileVersion, build_manifest, check_rel_path, path_key
from signal_rooms.files.conflicts import copy_path

ME = "ab" * 32


def _v(item, sha, ts, base=(), path="a.txt", size=1):
    """A version; sha None is a delete."""
    return FileVersion(item, ME, ts, path, path_key(path), sha, size if sha else 0, False,
                       tuple(base), "member", None)  # fmt: skip


def _copy(loser):
    return path_key(copy_path(loser))


def _shown(versions):
    """What the folder would hold: {key: (content, item)} without deleted paths."""
    manifest = build_manifest(versions)
    return {
        key: (entry.current.sha256, entry.current.item)
        for key, entry in manifest.items()
        if not entry.deleted
    }


FIRST = _v("0", "s0", 1)
A, B = _v("a", "sa", 10, ["0"]), _v("b", "sb", 20, ["0"])
ON_B = _v("c", "sc", 5, ["b"])  # an edit on the winner by a slow clock
CASES = {
    "edit and edit": ([FIRST, A, B], {"a.txt": "b", _copy(A): "a"}),
    "edit beats a delete made at the same time": (
        [FIRST, A, _v("d", None, 99, ["0"])],
        {"a.txt": "a"},
    ),
    "a slow clock's edit on the winner beats the loser": (
        [FIRST, A, B, ON_B],
        {"a.txt": "c", _copy(A): "a"},
    ),
    "the winner deleted leaves the copy only": (
        [FIRST, A, B, _v("d", None, 30, ["b"])],
        {_copy(A): "a"},
    ),
    "made again after a delete": (
        [FIRST, _v("d", None, 30, ["0"]), _v("n", "sn", 31, ["d"])],
        {"a.txt": "n"},
    ),
    "same content twice is no copy": (
        [FIRST, _v("a", "s", 10, ["0"]), _v("b", "s", 20, ["0"])],
        {"a.txt": "b"},
    ),
}


@pytest.mark.parametrize("name", CASES)
def test_settle(name):
    versions, expected = CASES[name]
    assert {key: item for key, (_, item) in _shown(versions).items()} == expected


def test_same_hash_with_another_size_gets_a_copy():
    bigger = _v("b", "sa", 20, ["0"], size=2)
    assert len(_shown([FIRST, A, bigger])) == 2


def test_copy_lives_like_a_file():
    base = [FIRST, A, B]
    key, path = _copy(A), copy_path(A)
    manifest = build_manifest(base)
    assert manifest["a.txt"].conflict and manifest[key].conflict
    assert manifest[key].copy_of == "a.txt" and manifest["a.txt"].copy_of is None

    edited = _v("e", "se", 40, ["a"], path=path)
    assert _shown([*base, edited])[key] == ("se", "e")
    gone = build_manifest([*base, _v("d", None, 40, ["a"], path=path)])
    assert gone[key].deleted and not gone["a.txt"].conflict

    twice = [edited, _v("f", "sf", 50, ["a"], path=path)]
    shown = _shown([*base, *twice])
    assert shown[key] == ("sf", "f") and shown[_copy(edited)] == ("se", "e")


@pytest.mark.parametrize(
    "path, starts, ends",
    [
        ("docs/plan.txt", "docs/plan (conflict from ", ", a1b2c3d4).txt"),
        ("x.tar.gz", "x.tar (conflict from ", ").gz"),
        (".env", ".env (conflict from ", ", a1b2c3d4)"),
        ("n" * 251 + ".txt", "n" * 100, ").txt"),
        (
            "/".join(["d" * 99] * 3 + ["d" * 97, "f"]),
            "conflict a1b2c3d4e5f6",
            "e5f6",
        ),  # no stem fits
    ],
)
def test_copy_path(path, starts, ends):
    name = copy_path(_v("a1b2c3d4e5f6" + "0" * 52, "s", 1, path=path))
    assert check_rel_path(name) == name
    assert name.startswith(starts) and name.endswith(ends)


def _random_versions(rng):
    versions = []
    for number in range(rng.randint(2, 14)):
        path = rng.choice(["a.txt", "b.txt"])
        if versions and rng.random() < 0.2:
            path = copy_path(rng.choice(versions))
        here = [v.item for v in versions if v.key == path_key(path)]
        here += [v.item for v in versions if _copy(v) == path_key(path)]
        base = rng.sample(here, min(len(here), rng.randint(0, 2)))
        sha = rng.choice(["s1", "s2", "s3", None])
        versions.append(_v(f"{number:064x}", sha, rng.randint(1, 9), base, path=path))
    return versions


def test_order_does_not_matter():
    for seed in range(200):
        rng = random.Random(seed)
        versions = _random_versions(rng)
        expected = build_manifest(versions)
        rng.shuffle(versions)
        assert build_manifest(versions) == expected, f"seed {seed}"


def test_a_long_edit_chain_needs_no_recursion():
    chain = [_v(f"{n:064x}", f"s{n}", n, [f"{n - 1:064x}"] if n else []) for n in range(5000)]
    rival = _v("f" * 64, "rival", 4000, [f"{10:064x}"])
    manifest = build_manifest([*chain, rival])
    assert manifest["a.txt"].current == chain[-1]
    assert manifest[_copy(rival)].current.sha256 == "rival"
