"""Bundles in and out of a real clone: only the peer's ref changes, and hostile ones are refused."""

import shutil
from dataclasses import dataclass, field

import pytest
from fakes.wip_repos import FP_A, FP_C, forge

from signal_rooms.code.bundle import MAX_BUNDLE_BYTES, BundleError, model
from signal_rooms.code.bundle.model import parse_offer
from signal_rooms.code.bundle.repo import (
    bundle_name,
    create_bundle,
    fetch_remote,
    has_commit,
    read_chunk,
    store_bundle,
)
from signal_rooms.code.snapshot import Snapshot, build_snapshot, wip_ref

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")

PEER_A = f"refs/signal/peers/{FP_A}/wip"


def _share(clones, out):
    """A's work in progress (edit, untracked file, unpushed .env change) as bundle + offer."""
    a = clones.a
    a.write("app.py", "line1\nEDITED\nline3\n")
    a.write("new.py", "print('hi')\n")
    a.write(".env", "OLD=2\n")
    a.git("add", ".env")
    a.git("commit", "-qm", "env")  # unpushed, and .env is excluded from sharing
    snapshot = build_snapshot(a.repo, FP_A)
    assert isinstance(snapshot, Snapshot)
    offer = create_bundle(a.repo, wip_ref(FP_A), out)
    return offer, out / bundle_name(offer.repo, offer.commit)


def test_round_trip_lands_only_in_peer_namespace(clones, tmp_path):
    out = tmp_path / "out"
    offer, path = _share(clones, out)
    b, before = clones.b, clones.b.state()

    stored = store_bundle(b.repo, FP_A, offer, path)

    assert stored == b.git("rev-parse", PEER_A) == offer.commit
    assert b.git("rev-list", "--parents", "-n1", offer.commit).split()[1:] == [
        clones.a.git("merge-base", "HEAD", "origin/main")
    ]
    assert b.git("show", f"{offer.commit}:.env") == "OLD=1"
    assert b.git("show", f"{offer.commit}:new.py") == "print('hi')"
    assert b.state() == before
    chunks, offset = b"", 0
    while piece := read_chunk(out, offer.repo, offer.commit, offset, 1000):
        chunks, offset = chunks + piece, offset + len(piece)
    assert chunks == path.read_bytes()


def _chain(a, tmp_path):
    """An honest bundle of two commits on the base: the header looks right, the shape isn't."""
    base = a.git("rev-parse", "origin/main")
    for name in ("one", "two"):
        a.write(f"{name}.txt", name)
        a.commit_all(name)
    a.git("update-ref", "refs/signal/chain", "HEAD")
    path = tmp_path / "chain.bundle"
    a.git("bundle", "create", "-q", str(path), "refs/signal/chain", f"^{base}")
    head = a.git("rev-parse", "HEAD")
    return model.Offer(a.repo.id, head, base, path.stat().st_size, "0" * 64), path


@dataclass
class Row:
    """One forged bundle: header refs and prerequisites with {commit} and {base} filled in."""

    refs: list[tuple[str, str]]
    prereqs: list[str] = field(default_factory=lambda: ["{base}"])
    caps: tuple[str, ...] = ()
    version: int = 2
    fingerprint: str = FP_A
    stored: bool = False
    chain: bool = False  # use a real two-commit bundle instead of forging the header


ONE = "{commit}"
NAMES = [
    Row([(ONE, "refs/heads/main")], stored=True),
    Row([(ONE, "../../heads/main")], stored=True),
    Row([(ONE, f"refs/signal/peers/{FP_C}/wip")], stored=True),
    Row([(ONE, "HEAD")], stored=True),
    Row([(ONE, "refs/heads/x"), ("{base}", "refs/heads/main")]),
    Row([("{base}", "refs/heads/x")]),
    Row([(ONE, "refs/heads/x")], prereqs=["{base}", "{commit}"]),
    Row([(ONE, "refs/heads/x")], prereqs=[]),
    Row([(ONE, "refs/heads/x")], caps=("@filter=blob:none",), version=3),
    Row([], chain=True),
    Row([(ONE, "refs/heads/x")], fingerprint="../x"),
    Row([(ONE, "refs/heads/x")], fingerprint=FP_A.lower()),
]


@pytest.mark.parametrize("row", NAMES)
def test_ref_namespace_table(clones, tmp_path, row):
    offer, real = _share(clones, tmp_path / "out")
    b, before = clones.b, clones.b.state()
    fill = {"{commit}": offer.commit, "{base}": offer.base}
    refs = [(fill.get(oid, oid), name) for oid, name in row.refs]
    prereqs = [fill.get(oid, oid) for oid in row.prereqs]
    path = forge(real, tmp_path / "forged.bundle", refs, prereqs, row.caps, row.version)
    if row.chain:
        offer, path = _chain(clones.a, tmp_path)

    if row.stored:
        store_bundle(b.repo, row.fingerprint, offer, path)
    else:
        with pytest.raises(BundleError):
            store_bundle(b.repo, row.fingerprint, offer, path)

    present = [r for r in b.git("for-each-ref", "refs/signal/").splitlines() if r]
    assert [r.split("\t")[1] for r in present] == ([PEER_A] if row.stored else [])
    assert b.state() == before


def test_oversize_and_missing_base(clones, tmp_path, monkeypatch):
    offer, _ = _share(clones, tmp_path / "out")
    args = offer.to_args()
    assert parse_offer(args) == offer
    for bad in (
        {**args, "size": MAX_BUNDLE_BYTES + 1},
        {**args, "ref": "refs/heads/main"},
        {**args, "member": FP_C},
        {**args, "base": offer.commit},
    ):
        with pytest.raises(ValueError):
            parse_offer(bad)
    monkeypatch.setattr("signal_rooms.code.bundle.repo.create.MAX_BUNDLE_BYTES", 10)
    big = tmp_path / "big"
    with pytest.raises(BundleError, match="50 MB"):
        create_bundle(clones.a.repo, wip_ref(FP_A), big)
    assert list(big.glob("*.bundle")) == []

    # The remote moved and B hasn't fetched: B lacks the base until fetch_remote.
    a, b = clones.a, clones.b
    a.git("reset", "-q", "--hard", "origin/main")
    a.write("moved.txt", "m\n")
    a.commit_all("moved")
    a.git("push", "-q", "origin", "HEAD:main")
    assert not has_commit(b.path, a.git("rev-parse", "HEAD"))
    fetch_remote(b.repo)
    assert has_commit(b.path, a.git("rev-parse", "HEAD"))
