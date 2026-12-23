"""Scenario conflicts: two members change one file at once and nothing is lost on any install.

A owns a full-trust room with B and C. Checks: two text edits and two binary edits made at once
leave the same two files on all three; an edit beats a delete made at the same time; deleting a
conflict copy removes it everywhere; and edits made while A's daemon is stopped end up the same.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from installs import Check, Cluster, wait_for  # noqa: E402
from member_room import converged, make_room  # noqa: E402
from proof_install import Install  # noqa: E402

from signal_rooms.files import scan_folder  # noqa: E402
from signal_rooms.store import get_room  # noqa: E402

INSTALLS = ("a", "b", "c")
CONVERGE_WAIT_S = 90
SYNC_WAIT_S = 90  # a delete waits out the brake's quiet time first


def _folder(install: Install, room: str) -> Path:
    return Path(get_room(install.state_dir, room).folder)


def _files(install: Install, room: str, stem: str) -> dict[str, bytes]:
    """The install's shared files whose name starts with `stem`: the file and its copies."""
    folder = _folder(install, room)
    try:
        found = scan_folder(folder).files.values()
        return {f.path: (folder / f.path).read_bytes() for f in found if f.path.startswith(stem)}
    except OSError:  # replaced or removed while we looked
        return {}


def _agree(cluster: Cluster, room: str, stem: str, texts: list[bytes]) -> dict[str, bytes] | None:
    """Wait until all three hold the same files for `stem`, with exactly `texts` in them."""

    def probe() -> dict[str, bytes] | None:
        seen = [_files(cluster[n], room, stem) for n in INSTALLS]
        same = seen[0] == seen[1] == seen[2]
        return seen[0] if same and sorted(seen[0].values()) == sorted(texts) else None

    result = wait_for(probe, SYNC_WAIT_S)
    if result is None:
        for name in INSTALLS:
            print(f"{name}: {sorted(_files(cluster[name], room, stem))}")
    return result


def _share(cluster: Cluster, room: str, name: str, data: bytes) -> bool:
    """A writes `name`; True once all three hold it."""
    (_folder(cluster["a"], room) / name).write_bytes(data)
    return _agree(cluster, room, name, [data]) is not None


def _both(cluster: Cluster, room: str, name: str, mine: bytes, theirs: bytes) -> None:
    """A and B write `name` back to back, before either can have the other's version."""
    (_folder(cluster["a"], room) / name).write_bytes(mine)
    (_folder(cluster["b"], room) / name).write_bytes(theirs)


def _edits(cluster: Cluster, room: str, stem: str, ext: str, texts: tuple) -> list[Check]:
    """Both edit one shared file at once: the same two files, both texts, everywhere."""
    name, (first, mine, theirs) = f"{stem}.{ext}", texts
    if not _share(cluster, room, name, first):
        return [(False, f"all three get {name}")]
    _both(cluster, room, name, mine, theirs)
    held = _agree(cluster, room, stem, [mine, theirs])
    named = held is not None and name in held and any(" (conflict from " in p for p in held)
    return [(named, f"two edits of {name} at once: both texts on all three, one as a copy")]


def _delete_and_edit(cluster: Cluster, room: str) -> list[Check]:
    """A deletes while B edits: the edit stays."""
    if not _share(cluster, room, "keep.txt", b"first"):
        return [(False, "all three get keep.txt")]
    (_folder(cluster["a"], room) / "keep.txt").unlink()
    (_folder(cluster["b"], room) / "keep.txt").write_bytes(b"edited meanwhile")
    held = _agree(cluster, room, "keep", [b"edited meanwhile"])
    return [(held is not None, "A's delete loses to B's edit: the edit is on all three")]


def _delete_copy(cluster: Cluster, room: str) -> list[Check]:
    """A deletes the copy of plan.txt: it goes everywhere and the main file stays."""
    held = _files(cluster["a"], room, "plan")
    copies = [path for path in held if " (conflict from " in path]
    if len(copies) != 1:
        return [(False, "A holds one copy of plan.txt to delete")]
    main = held["plan.txt"]
    (_folder(cluster["a"], room) / copies[0]).unlink()
    gone = _agree(cluster, room, "plan", [main])
    return [(gone is not None, "A's delete of the copy removes it on all three; plan.txt stays")]


def _offline(cluster: Cluster, room: str) -> list[Check]:
    """A's daemon is stopped while A and B edit; after it starts, all agree."""
    if not _share(cluster, room, "later.txt", b"first"):
        return [(False, "all three get later.txt")]
    cluster["a"].stop()
    _both(cluster, room, "later.txt", b"A while stopped", b"B meanwhile")
    cluster["a"].start(cluster.options.relay_only)
    held = _agree(cluster, room, "later", [b"A while stopped", b"B meanwhile"])
    return [(held is not None, "edits made while A was stopped: both texts on all three")]


def run(cluster: Cluster) -> list[Check]:
    """The conflict checks, in the order of the scenario description."""
    log = make_room(cluster)
    members = [cluster[n] for n in INSTALLS]
    same = wait_for(lambda: converged(members, log), CONVERGE_WAIT_S)
    checks: list[Check] = [(same is not None, "A, B and C show one log head and hello closed")]
    if same is None:
        return checks
    room = log.room
    checks += _edits(cluster, room, "plan", "txt", (b"the plan", b"A's plan", b"B's plan"))
    binary = (bytes(range(256)), b"\x00A" * 3000, b"\xffB" * 3000)
    checks += _edits(cluster, room, "data", "bin", binary)
    for step in (_delete_and_edit, _delete_copy, _offline):
        checks += step(cluster, room)
    return checks
