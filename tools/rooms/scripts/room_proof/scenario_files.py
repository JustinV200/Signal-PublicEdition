"""Scenario files: A, B and C share a room folder; edits, an offline member and a 50 MB file sync.

A owns a full-trust room with B and C. Checks: an edit on A reaches B within 15 s and shows as
synced; an edit made while B was off reaches B from C alone; a 50 MB file shows "syncing" on B and
arrives intact; a delete on C removes B's copy.
"""

import hashlib
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from installs import Check, Cluster, wait_for  # noqa: E402
from member_room import call, converged, is_online, make_room  # noqa: E402
from proof_install import Install  # noqa: E402
from remote.calls import room_folder  # noqa: E402

INSTALLS = ("a", "b", "c")
CONVERGE_WAIT_S = 90
ONLINE_WAIT_S = 60
EDIT_WAIT_S = 15
OFFLINE_WAIT_S = 120
BIG_WAIT_S = 180
DELETE_WAIT_S = 30
BIG_BYTES = 50 << 20
# Through an n0 relay one 512 KiB frame takes about 11 s (measured, ~47 KB/s), so a relay-only run
# sends a file of a few chunks: the same checks, in a time that fits the waits.
RELAY_BIG_BYTES = 3 << 20
POLL_FAST_S = 0.2


def _write(install: Install, room: str, rel: str, data: bytes) -> None:
    """Write a file into the room folder through a temp outside it and one atomic replace."""
    target = room_folder(install, room) / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = install.state_dir / "proof-write.tmp"
    temp.write_bytes(data)
    temp.replace(target)


def _has(install: Install, room: str, rel: str, sha: str) -> bool | None:
    """True once the install's copy of `rel` has the sha256 `sha`."""
    path = room_folder(install, room) / rel
    try:
        return True if hashlib.sha256(path.read_bytes()).hexdigest() == sha else None
    except OSError:
        return None


def _row(install: Install, room: str, rel: str) -> dict | None:
    """The install's /files/list row for `rel`."""
    reply = call(install, "/files/list", {"room": room})
    rows = [r for r in (reply or {}).get("rows", []) if r["path"] == rel]
    return rows[0] if rows else None


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _first_edit(cluster: Cluster, room: str) -> list[Check]:
    """A writes notes.txt; B holds it within 15 s and lists it as synced."""
    a, b = cluster["a"], cluster["b"]
    data = random.Random(1).randbytes(4000)
    started = time.monotonic()
    _write(a, room, "notes.txt", data)
    arrived = wait_for(lambda: _has(b, room, "notes.txt", _sha(data)), EDIT_WAIT_S, POLL_FAST_S)
    seconds = time.monotonic() - started
    print(f"notes.txt reached B in {seconds:.1f} s")
    row = wait_for(lambda: r if (r := _row(b, room, "notes.txt")) and r["synced_at"] else None, 5)
    return [
        (arrived is not None, f"A's notes.txt reaches B within {EDIT_WAIT_S} s"),
        (bool(row) and row["state"] == "synced", "B lists notes.txt as synced with a synced_at"),
    ]


def _offline_checks(cluster: Cluster, room: str) -> list[Check]:
    """B is off while A edits; C gets the edit, A goes off, B returns and gets it from C."""
    a, b, c = cluster["a"], cluster["b"], cluster["c"]
    b.stop()
    data = random.Random(2).randbytes(6000)
    _write(a, room, "notes.txt", data)
    on_c = wait_for(lambda: _has(c, room, "notes.txt", _sha(data)), EDIT_WAIT_S * 4, POLL_FAST_S)
    a.stop()
    b.start(cluster.options.relay_only)
    online = b.wait_until(is_online, ONLINE_WAIT_S) is not None
    got = wait_for(lambda: _has(b, room, "notes.txt", _sha(data)), OFFLINE_WAIT_S)
    return [
        (on_c is not None, "C gets A's edit while B is off"),
        (online, "B is back online with A off"),
        (got is not None, "B has the edit within 120 s, from C"),
    ]


def _big_checks(cluster: Cluster, room: str) -> list[Check]:
    """C writes 50 MB; B shows syncing, then holds it intact."""
    a, b, c = cluster["a"], cluster["b"], cluster["c"]
    a.start(cluster.options.relay_only)
    a.wait_until(is_online, ONLINE_WAIT_S)
    size = RELAY_BIG_BYTES if cluster.options.relay_only else BIG_BYTES
    data = random.Random(3).randbytes(size)
    sha, started = _sha(data), time.monotonic()
    _write(c, room, "big.bin", data)
    seen = {"syncing": False}

    def poll() -> bool | None:
        row = _row(b, room, "big.bin")
        seen["syncing"] |= bool(row) and row["state"] == "syncing"
        return _has(b, room, "big.bin", sha)

    arrived = wait_for(poll, BIG_WAIT_S, POLL_FAST_S)
    seconds = time.monotonic() - started
    print(f"big.bin reached B in {seconds:.0f} s ({size / (1 << 20) / seconds:.1f} MB/s)")
    return [
        (seen["syncing"], "B lists big.bin as syncing while it arrives"),
        (arrived is not None, "B's big.bin matches C's within 180 s"),
    ]


def _delete_check(cluster: Cluster, room: str) -> list[Check]:
    """C deletes notes.txt; B's copy goes."""
    b, c = cluster["b"], cluster["c"]
    (room_folder(c, room) / "notes.txt").unlink()
    gone = wait_for(
        lambda: True if not (room_folder(b, room) / "notes.txt").exists() else None, DELETE_WAIT_S
    )
    return [(gone is not None, "C's delete of notes.txt removes B's copy within 30 s")]


def run(cluster: Cluster) -> list[Check]:
    """The file checks, in the order of the scenario description."""
    log = make_room(cluster)
    members = [cluster[n] for n in "abc"]
    same = wait_for(lambda: converged(members, log), CONVERGE_WAIT_S)
    checks: list[Check] = [(same is not None, "A, B and C show one log head and hello closed")]
    if same is None:
        return checks
    for step in (_first_edit, _offline_checks, _big_checks, _delete_check):
        checks += step(cluster, log.room)
    return checks
