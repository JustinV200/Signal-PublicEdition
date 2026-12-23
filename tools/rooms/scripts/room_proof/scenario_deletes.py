"""Scenario deletes: a mass delete in a room folder waits for a person's OK.

A and B share a full-trust room. A writes 30 files, then deletes them all: A holds the deletes
(also across a daemon restart) and B's log gets none. A puts 5 back, so 25 stay held; a yes with
a wrong digest is refused and the right one posts exactly those 25. Then 2 more deletes go out by
themselves. Last, A writes 25 more files and deletes them: restoring the held list brings them back
and posts nothing.
"""

import sys
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from fakes.sync_room import RoomLog, register, signer_of  # noqa: E402
from installs import Check, Cluster, wait_for  # noqa: E402
from member_room import call, converged, is_online  # noqa: E402
from proof_install import Install  # noqa: E402

from signal_rooms.content import ContentStore  # noqa: E402
from signal_rooms.identity import load_identity  # noqa: E402
from signal_rooms.store import get_room  # noqa: E402

INSTALLS = ("a", "b")
FILES = [f"note{n:02}.txt" for n in range(30)]
BACK = FILES[:5]
MORE = [f"extra{n:02}.txt" for n in range(25)]
CONVERGE_WAIT_S = 60
SYNC_WAIT_S = 45
HELD_WAIT_S = 30
ONLINE_WAIT_S = 60


def _room(cluster: Cluster) -> RoomLog:
    """A's room with B as a member, both holding the whole log."""
    people = [
        signer_of(SimpleNamespace(identity=load_identity(cluster[n].state_dir))) for n in INSTALLS
    ]
    log = RoomLog(people[0])
    log.join(people[1], [people[0]])
    for name in INSTALLS:
        register(cluster[name].state_dir, cluster[name].rooms_home, log, log.records())
    return log


def _folder(install: Install, room: str) -> Path:
    return Path(get_room(install.state_dir, room).folder)


def _versions(install: Install, room: str) -> tuple[int, int]:
    """(file versions, deletes) among the room's items on this install's disk."""
    store = ContentStore(_folder(install, room) / "log" / "items", room)
    store.load()
    found = [
        store.fields(record.hash)
        for author in store.index.authors()
        for record in store.index.of_author(author, 1)
        if record.body["type"] == "file_version"
    ]
    deletes = sum(1 for fields in found if fields and fields["sha256"] is None)
    return len(found) - deletes, deletes


def _held(install: Install, room: str, count: int, timeout_s: float) -> dict | None:
    """/files/deletes once it lists exactly `count`."""

    def probe() -> dict | None:
        reply = call(install, "/files/deletes", {"room": room})
        return reply if reply and reply["held"] == count else None

    return wait_for(probe, timeout_s)


def _logged(install: Install, room: str, want: tuple[int, int]) -> bool:
    return wait_for(lambda: _versions(install, room) == want or None, SYNC_WAIT_S) is not None


def _send(a: Install, room: str, count: int, digest: str) -> dict | None:
    body = {"room": room, "count": count, "digest": digest}
    return call(a, "/files/deletes/send", body, console=True)


def _restore_checks(a: Install, b: Install, room: str) -> list[Check]:
    """A mass delete that is restored: the files come back and no delete goes out."""
    folder = _folder(a, room)
    for name in MORE:
        (folder / name).write_text(f"{name}\n", encoding="utf-8")
    signed = _logged(a, room, (55, 27)) and _logged(b, room, (55, 27))
    if not signed:
        return [(False, "25 more files are signed and in both logs")]
    # A restore brings back what another member holds, so B must have the files, not just the items.
    theirs = _folder(b, room)
    if wait_for(lambda: all((theirs / n).is_file() for n in MORE) or None, SYNC_WAIT_S) is None:
        return [(False, "B holds the 25 new files")]
    for name in MORE:
        (folder / name).unlink()
    if _held(a, room, len(MORE), HELD_WAIT_S) is None:
        return [(False, "their deletes are held on A")]
    started = time.monotonic()
    done = call(a, "/files/deletes/restore", {"room": room}, console=True)
    back = wait_for(lambda: all((folder / n).is_file() for n in MORE) or None, SYNC_WAIT_S)
    print(f"restored files were back after {time.monotonic() - started:.1f} s")
    time.sleep(3)
    quiet = _versions(a, room) == _versions(b, room) == (55, 27)
    return [
        (done == {"restored": len(MORE)}, "restoring the held list says 25"),
        (back is not None, "the files come back"),
        (quiet, "restoring posted nothing"),
    ]


def run(cluster: Cluster) -> list[Check]:
    """The delete brake checks, in the order of the scenario description."""
    a, b = cluster["a"], cluster["b"]
    log = _room(cluster)
    room = log.room
    if wait_for(lambda: converged([a, b], log), CONVERGE_WAIT_S) is None:
        return [(False, "A and B show one log head and hello closed")]
    folder = _folder(a, room)
    for name in FILES:
        (folder / name).write_text(f"{name}\n", encoding="utf-8")
    signed = _logged(a, room, (30, 0)) and _logged(b, room, (30, 0))
    checks: list[Check] = [(signed, "30 files are signed and in both logs")]
    if not signed:
        return checks

    for name in FILES:
        (folder / name).unlink()
    held = _held(a, room, 30, HELD_WAIT_S)
    quiet = _versions(b, room) == (30, 0)
    checks += [(held is not None, "all 30 deletes are held on A"), (quiet, "B got no delete")]
    if held is None:
        return checks

    a.stop()
    a.start(cluster.options.relay_only)
    online = a.wait_until(is_online, ONLINE_WAIT_S) is not None
    still = online and _held(a, room, 30, HELD_WAIT_S) is not None
    unposted = _versions(a, room) == _versions(b, room) == (30, 0)
    checks += [(still, "still held after a daemon restart"), (unposted, "nothing was posted")]

    for name in BACK:
        (folder / name).write_text(f"{name}\n", encoding="utf-8")
    held = _held(a, room, 25, HELD_WAIT_S)
    checks.append((held is not None, "5 files put back: 25 are held"))
    if held is None:
        return checks

    wrong = "0" * 64 if held["digest"] != "0" * 64 else "1" * 64
    refused = _send(a, room, 25, wrong) is None and _versions(a, room)[1] == 0
    checks.append((refused, "a yes with a wrong digest is refused"))
    sent = _send(a, room, 25, held["digest"])
    checks.append((sent == {"sent": 25}, "the yes with the right count and digest sends 25"))
    arrived = _logged(b, room, (30, 25))
    time.sleep(3)  # a scan interval and more: no extra delete may follow
    checks.append((arrived and _versions(b, room) == (30, 25), "B's log holds exactly 25 deletes"))

    for name in BACK[:2]:
        (folder / name).unlink()
    alone = _logged(b, room, (30, 27)) and _held(a, room, 0, HELD_WAIT_S) is not None
    checks.append((alone, "2 more deletes go out by themselves"))
    return checks + _restore_checks(a, b, room)
