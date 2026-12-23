"""check_conflicts on real temp repos: both members see the same files and .git stays untouched."""

import pytest

from signal_rooms.code.conflicts import ConflictError, check_conflicts

FP_A = "-".join(["AAAA"] * 8)
FP_B = "-".join(["BBBB"] * 8)
MAIN = "refs/remotes/origin/main"
F_A, F_B = "A\nl2\nl3\n", "B\nl2\nl3\n"


def _shared(warnings, other):
    """The shared paths of the warning against `other` (None = main); () when there is none."""
    found = [w.shared for w in warnings if w.other == other]
    assert len(found) <= 1
    return found[0] if found else ()


@pytest.mark.parametrize(
    ("own", "peer", "upstream", "expect_peer", "expect_main"),
    [
        pytest.param({"f.txt": F_A}, {"f.txt": F_B}, None, ("f.txt",), (), id="content"),
        pytest.param({"f.txt": F_A}, {"g.txt": "x\n"}, None, (), (), id="clean"),
        pytest.param({"b.bin": b"A\0"}, {"b.bin": b"B\0"}, None, ("b.bin",), (), id="binary"),
        pytest.param(
            {"del.txt": "e\n"}, {"del.txt": None}, None, ("del.txt",), (), id="modify-delete"
        ),
        pytest.param(
            {"ren.txt": None, "renA.txt": "r\n"},
            {"ren.txt": None, "renB.txt": "r\n"},
            None,
            (),  # rename detection is off, so two different new names don't conflict
            (),
            id="rename-rename",
        ),
        pytest.param(
            {"f.txt": None, "n.txt": F_A},
            {"f.txt": F_B},
            None,
            ("f.txt",),
            (),
            id="rename-modify",
        ),
        pytest.param(
            {"g.txt": "gA\n"}, {"h.txt": "h\n"}, {"g.txt": "up\n"}, (), ("g.txt",), id="bases"
        ),
    ],
)
def test_conflict_table(repo, own, peer, upstream, expect_peer, expect_main):
    seed = repo.git("rev-parse", "main")
    own_commit = repo.commit(seed, own)
    peer_parent = repo.move_main(upstream) if upstream else seed
    peer_commit = repo.commit(peer_parent, peer)
    # Both members' snapshots, as each of them sees them in the same clone.
    repo.git("update-ref", f"refs/signal/wip/{FP_A}", own_commit)
    repo.git("update-ref", f"refs/signal/peers/{FP_B}/wip", peer_commit)
    repo.git("update-ref", f"refs/signal/wip/{FP_B}", peer_commit)
    repo.git("update-ref", f"refs/signal/peers/{FP_A}/wip", own_commit)
    before = repo.state()

    from_a = check_conflicts(repo.linked, FP_A, MAIN)
    from_b = check_conflicts(repo.linked, FP_B, MAIN)

    assert _shared(from_a, FP_B) == _shared(from_b, FP_A) == expect_peer
    assert _shared(from_a, None) == expect_main
    assert _shared(from_b, None) == ()
    assert repo.state() == before


def test_bad_peers_skipped_and_no_own_wip(repo):
    seed = repo.git("rev-parse", "main")
    assert check_conflicts(repo.linked, FP_A, MAIN) == []  # no own WIP, nothing to conflict
    repo.git("update-ref", f"refs/signal/wip/{FP_A}", repo.commit(seed, {"f.txt": F_A}))
    good = repo.commit(seed, {"f.txt": F_B})
    fp = {name: "-".join([name * 4] * 8) for name in "CDE"}
    bad = {
        "refs/signal/peers/not-a-fp/wip": good,
        f"refs/signal/peers/{fp['C']}/wip": repo.git(
            "commit-tree", "-p", seed, "-p", good, "-m", "x", repo.git("rev-parse", "main^{tree}")
        ),
        f"refs/signal/peers/{fp['D']}/wip": repo.git("rev-parse", "main^{tree}"),
        f"refs/signal/peers/{fp['E']}/wip": repo.commit(None, {"f.txt": F_B}),
        f"refs/signal/peers/{FP_B}/other": good,
        f"refs/signal/peers/{FP_B}/wip": good,
    }
    for ref, target in bad.items():
        repo.git("update-ref", ref, target)

    warnings = check_conflicts(repo.linked, FP_A, MAIN)

    assert [(w.other, w.shared) for w in warnings] == [(FP_B, ("f.txt",))]
    for main in ("-x", "refs/remotes/origin/nope"):
        with pytest.raises(ConflictError):
            check_conflicts(repo.linked, FP_A, main)
