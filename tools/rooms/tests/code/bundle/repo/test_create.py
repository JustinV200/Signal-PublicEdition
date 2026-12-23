"""Rebuild snapshots: on the receiver's base, in their own ref, never moving our WIP ref."""

import shutil

import pytest
from fakes.wip_repos import FP_A, FP_B

from signal_rooms.code.bundle.repo import create_bundle, rebuild_ref
from signal_rooms.code.snapshot import Snapshot, SnapshotError, build_snapshot, wip_ref

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")


def test_rebuild_on_have_leaves_own_ref(clones, tmp_path):
    a = clones.a
    old_main = a.git("rev-parse", "origin/main")  # the receiver's base, S0
    a.write("app.py", "line1\nA\nline3\n")
    a.commit_all("s1")
    a.git("push", "-q", "origin", "HEAD:main")
    a.git("fetch", "-q", "origin")  # A now sits on a newer pushed base, S1
    a.write("app.py", "line1\nA\nmore\n")
    own = build_snapshot(a.repo, FP_A)
    assert isinstance(own, Snapshot)
    assert own.base == a.git("rev-parse", "origin/main") != old_main

    rebuilt = build_snapshot(a.repo, FP_A, old_main, ref=rebuild_ref(FP_B))

    assert isinstance(rebuilt, Snapshot)
    assert a.git("rev-list", "--parents", "-n1", rebuilt.commit).split()[1:] == [old_main]
    offer = create_bundle(a.repo, rebuild_ref(FP_B), tmp_path / "out")
    assert offer.base == old_main
    assert a.git("rev-parse", wip_ref(FP_A)) == own.commit
    with pytest.raises(SnapshotError):
        build_snapshot(a.repo, FP_A, ref="refs/heads/x")
