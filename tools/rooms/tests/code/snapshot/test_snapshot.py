"""build_snapshot: one commit on the merge-base, the member's repo left alone, sane skips."""

import shutil

import pytest

from signal_rooms.code.snapshot import Skipped, Snapshot, SnapshotError, build_snapshot

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")

FP = "ABCD-EFGH-IJKL-MNOP-QRST-UVWX-YZ23-4567"
HOOKS = ("pre-commit", "post-index-change", "reference-transaction")


def test_single_parent_on_merge_base_and_member_untouched(clone, tmp_path):
    hooks, markers = tmp_path / "hooks", tmp_path / "markers"
    hooks.mkdir()
    markers.mkdir()
    for hook in HOOKS:
        script = hooks / hook
        script.write_text(f"#!/bin/sh\ntouch '{(markers / hook).as_posix()}'\n")
        script.chmod(0o755)
    clone.git("config", "core.hooksPath", str(hooks))
    clone.write(".env", "NEW=2\n")
    clone.write("app.py", "v2\n")
    clone.commit_all()  # an unpushed commit, then more work on top
    clone.write("app.py", "v3\n")
    clone.write("staged.txt", "s\n")
    clone.git("add", "staged.txt")
    clone.write("fresh.txt", "f\n")
    for marker in markers.iterdir():
        marker.unlink()
    before = clone.state()

    result = build_snapshot(clone.linked(), FP)

    assert isinstance(result, Snapshot)
    parents = clone.git("rev-list", "--parents", "-n1", result.commit).split()[1:]
    assert parents == [clone.git("merge-base", "HEAD", "origin/main")] == [result.base]
    assert clone.git("rev-parse", f"refs/signal/wip/{FP}") == result.commit
    assert clone.git("log", "-1", "--format=%an %ae %cn %ce", result.commit) == (
        "Signal WIP wip@signal.invalid Signal WIP wip@signal.invalid"
    )
    assert clone.git("show", f"{result.tree}:.env") == "OLD=1"
    assert clone.state() == before
    assert list(markers.iterdir()) == []


@pytest.mark.parametrize(
    "case", ["unchanged", "sharing off", "branch not shared", "nothing to share"]
)
def test_skips_table(clone, case):
    rules = {}
    clone.write("app.py", "v2\n")
    if case == "unchanged":
        assert isinstance(build_snapshot(clone.linked(), FP), Snapshot)
    elif case == "sharing off":
        rules = {"shared": False}
    elif case == "branch not shared":
        rules = {"branches": ("release/*",)}
    else:
        clone.git("checkout", "--", "app.py")
    result = build_snapshot(clone.linked(**rules), FP)
    assert result == Skipped(case)
    refs = clone.git("for-each-ref", "refs/signal/wip/").splitlines()
    assert len(refs) == (1 if case == "unchanged" else 0)


def test_upstream_override_and_bad_fingerprint(clone):
    older = clone.git("rev-parse", "HEAD")
    clone.write("app.py", "v2\n")
    clone.commit_all()
    # A local-only commit as upstream would leak unpushed work: refused.
    with pytest.raises(SnapshotError):
        build_snapshot(clone.linked(), FP, upstream=clone.git("rev-parse", "HEAD"))
    clone.write("app.py", "v3\n")
    result = build_snapshot(clone.linked(), FP, upstream=older)
    assert isinstance(result, Snapshot) and result.base == older
    for bad in ("../X", FP.lower()):
        with pytest.raises(SnapshotError):
            build_snapshot(clone.linked(), bad)
    refs = clone.git("for-each-ref", "--format=%(refname)", "refs/signal/wip/").splitlines()
    assert len(refs) == 1 and refs == [f"refs/signal/wip/{FP}"]
