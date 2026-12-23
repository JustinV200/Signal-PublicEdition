"""Scenario dm: A and B, who share a room, message each other directly over real iroh links.

A starts, B accepts, they chat both ways and the CLI token sees nothing; both switch the folder on
and a file crosses; A switches it off, B deletes its copy, and switching it on again brings the
copy back instead of deleting A's; A ends it; then both start at once (neither card arriving first)
and end in one open direct message; A blocks B and B's next card never shows; last, A asks C and
cancels, and the request leaves C's list.
"""

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from installs import Check, Cluster, wait_for  # noqa: E402
from member_room import call, converged, is_online, make_room  # noqa: E402
from proof_install import Install  # noqa: E402

from signal_rooms.identity import load_identity  # noqa: E402

INSTALLS = ("a", "b", "c")  # make_room's shared room has three members
CONVERGE_WAIT_S = 90
ONLINE_WAIT_S = 60
SEEN_WAIT_S = 90  # past one 30 s resend of a card
RESEND_S = 40
OFF_QUIET_S = 20  # longer than a delete waits before it is posted


def _key(install: Install) -> str:
    return load_identity(install.state_dir).identity_public_key


def _open(install: Install, other: Install) -> dict | None:
    return call(install, "/dm/open", {"member": _key(other)}, console=True)


def _list(install: Install) -> dict:
    return call(install, "/dm/list", {}, console=True) or {"dms": [], "requests": []}


def _one(install: Install, state: str) -> dict | None:
    """The install's only direct message row, once it is in `state`."""
    rows = _list(install)["dms"]
    return rows[0] if len(rows) == 1 and rows[0]["state"] == state else None


def _sees(install: Install, room: str, texts: set[str]) -> bool | None:
    reply = call(install, "/chat/list", {"room": room}, console=True)
    have = {m["text"] for m in reply["messages"]} if reply else set()
    return True if texts <= have else None


def _talk(a: Install, b: Install) -> tuple[list[Check], str | None]:
    """Start, accept, chat and check the CLI is shut out; the checks and the room id."""
    started = _open(a, b)
    asked = started and wait_for(lambda: _list(b)["requests"] or None, SEEN_WAIT_S)
    checks = [(bool(asked), "A starts a direct message and B sees the request")]
    if not asked or not _open(b, a):
        return [*checks, (False, "B accepts")], None
    room = started["room"]
    opened = wait_for(lambda: _one(a, "open"), SEEN_WAIT_S)
    checks.append((bool(opened), "B accepts and both have it open"))
    for install, text in ((a, "hello from A"), (b, "hello from B")):
        call(install, "/chat/send", {"room": room, "text": text}, console=True)
    both = {"hello from A", "hello from B"}
    seen = all(wait_for(lambda i=i: _sees(i, room, both), SEEN_WAIT_S) for i in (a, b))
    checks.append((seen, "they chat both ways"))
    refused = call(a, "/chat/list", {"room": room}) is None
    checks.append((refused, "the CLI token is told there is no such room"))
    return checks, room


def _mode(install: Install, room: str, on: bool) -> bool:
    return call(install, "/dm/mode", {"room": room, "folder": on}, console=True) is not None


def _folder(install: Install) -> Path | None:
    """The direct message's folder, once it is made."""
    row = _one(install, "open")
    return Path(row["files_folder"]) if row and row["files_folder"] else None


def _write(install: Install, name: str, text: str) -> None:
    """Write a file into the folder through a temp outside it and one `os.replace`."""
    temp = install.state_dir / "proof-write.tmp"
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, _folder(install) / name)


def _holds(install: Install, files: dict[str, str]) -> bool | None:
    """True once the folder has each of `files` with its text."""
    try:
        folder = _folder(install)
        same = all((folder / n).read_text(encoding="utf-8") == text for n, text in files.items())
    except OSError:
        return None
    return True if same else None


def _is_off(install: Install) -> bool | None:
    row = _one(install, "open")
    return True if row and not row["folder"] else None


def _folder_checks(a: Install, b: Install, room: str) -> list[Check]:
    """The folder on, a file, off, and on again after a delete."""
    on = _mode(a, room, True) and _mode(b, room, True)
    made = on and wait_for(lambda: _folder(a) and _folder(b), SEEN_WAIT_S)
    if not made:
        return [(False, "both switch the folder on and each gets one")]
    checks: list[Check] = [(True, "both switch the folder on and each gets one")]
    _write(a, "notes.txt", "from A")
    crossed = wait_for(lambda: _holds(b, {"notes.txt": "from A"}), SEEN_WAIT_S)
    checks.append((bool(crossed), "A's file reaches B"))
    if not crossed:
        return checks
    off = _mode(a, room, False) and wait_for(lambda: _is_off(b), SEEN_WAIT_S)
    (_folder(b) / "notes.txt").unlink()
    _write(a, "later.txt", "written while off")
    time.sleep(OFF_QUIET_S)
    quiet = bool(off) and not (_folder(b) / "later.txt").exists()
    checks.append((quiet, "A switches it off and nothing more crosses"))
    both = {"notes.txt": "from A", "later.txt": "written while off"}
    again = _mode(a, room, True) and _mode(b, room, True)
    back = again and all(wait_for(lambda i=i: _holds(i, both), SEEN_WAIT_S) for i in (a, b))
    checks.append((bool(back), "on again, B's delete doesn't reach A and both hold both files"))
    return checks


def _double_start(cluster: Cluster, a: Install, b: Install) -> list[Check]:
    """Each starts while the other is off, so neither card arrives before both have."""
    b.stop()
    first = _open(a, b)
    a.stop()
    b.start(cluster.options.relay_only)
    b.wait_until(is_online, ONLINE_WAIT_S)
    second = _open(b, a)
    a.start(cluster.options.relay_only)
    a.wait_until(is_online, ONLINE_WAIT_S)
    if not (first and second and first["room"] != second["room"]):
        return [(False, "both start a direct message at once")]
    winner = min(first["room"], second["room"])

    def settled() -> bool | None:
        rows = [_one(i, "open") for i in (a, b)]
        return True if all(r and r["room"] == winner for r in rows) else None

    return [(bool(wait_for(settled, SEEN_WAIT_S)), "both at once end in one open direct message")]


def _block(a: Install, b: Install) -> list[Check]:
    """A ends the open one with a block; B's next card never shows."""
    row = _one(a, "open")
    ended = row and call(a, "/dm/end", {"room": row["room"], "block": True}, console=True)
    told = ended and wait_for(lambda: _one(b, "ended"), SEEN_WAIT_S)
    again = told and _open(b, a)
    if not again:
        return [(False, "A ends it with a block and B starts again")]
    time.sleep(RESEND_S)
    quiet = not _list(a)["requests"] and again["state"] == "waiting"
    return [(quiet, "a blocked person's new card shows nowhere and they just see waiting")]


def _cancel(a: Install, c: Install) -> list[Check]:
    """A asks C and cancels while waiting."""
    started = _open(a, c)
    asked = started and wait_for(lambda: _list(c)["requests"] or None, SEEN_WAIT_S)
    ended = asked and call(a, "/dm/end", {"room": started["room"], "block": False}, console=True)
    gone = ended and wait_for(lambda: None if _list(c)["requests"] else True, SEEN_WAIT_S)
    return [(bool(gone), "A asks C and cancels, and the request leaves C's list")]


def run(cluster: Cluster) -> list[Check]:
    """The direct message checks, in the order of the scenario description."""
    a, b, c = (cluster[n] for n in "abc")
    log = make_room(cluster, mode="chat_only", full="abc")
    same = wait_for(lambda: converged([a, b, c], log), CONVERGE_WAIT_S)
    checks: list[Check] = [(same is not None, "A, B and C converge in the shared room")]
    if same is None:
        return checks
    talk, room = _talk(a, b)
    checks += talk
    if room is None:
        return checks
    checks += _folder_checks(a, b, room)
    call(a, "/dm/end", {"room": room, "block": False}, console=True)
    ended = wait_for(lambda: _one(b, "ended"), SEEN_WAIT_S)
    checks.append((bool(ended), "A ends it and B sees it ended"))
    return checks + _double_start(cluster, a, b) + _block(a, b) + _cancel(a, c)
