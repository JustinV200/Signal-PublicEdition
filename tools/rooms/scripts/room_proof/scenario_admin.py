"""Scenario admin: mode and opt-in, a forged kick, a real kick, and a rotate that undoes it.

A owns a Secure room with B and C. Step 2: A moves the room to Full trust; C opts in, B doesn't,
and both admin views say so; a file from A reaches C only. Step 3: B forges a kick of C through the
test-signing route (the rules check is skipped): A and C show it dropped with the rules' reason, and
C still gets A's next line. Step 4: A kicks C for real: C shows `removed` and gets neither A's nor
B's next line, though its log goes on past them; no file reaches it either. Step 5: A rotates the
owner key with the recovery code, voiding the kick: C is a member again and catches up on both
lines, and A (whose key is no longer the owner) shows `removed`.
"""

import hashlib
import sys
import time
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from installs import Check, Cluster, wait_for  # noqa: E402
from member_room import call, converged, make_room  # noqa: E402
from proof_install import Install  # noqa: E402

from signal_rooms.identity import load_identity  # noqa: E402
from signal_rooms.store import get_room  # noqa: E402

INSTALLS = ("a", "b", "c")
CONVERGE_WAIT_S = 90
SEEN_WAIT_S = 60
STATUS_WAIT_S = 60
STAYS_OUT_S = 15
FILE_WAIT_S = 90
ROTATE_WAIT_S = 90
FORGED_KICK_REASON = "only the owner or a manager can kick"
NEW_SECOND_S = 1.1  # item ts are whole seconds


def _lists(install: Install, room: str, item_hash: str) -> list[dict] | None:
    """The install's chat thread once it holds `item_hash` (None until then)."""
    reply = call(install, "/chat/list", {"room": room, "limit": 200})
    messages = reply["messages"] if reply else None
    return messages if messages and any(m["hash"] == item_hash for m in messages) else None


def _verdict(install: Install, room: str, entry: str) -> dict | None:
    """The install's /admin/log row for `entry` once it holds it (None until then)."""
    reply = call(install, "/admin/log", {"room": room, "limit": 500})
    rows = [r for r in (reply or {}).get("rows", []) if r["hash"] == entry]
    return rows[0] if rows else None


def _index_status(install: Install, room: str) -> str | None:
    entry = get_room(install.state_dir, room)
    return entry.status if entry else None


def _forged_kick(cluster: Cluster, room: str, c_key: str) -> list[Check]:
    """Step 3: B's kick of C is dropped on A and C; C stays a member and chat still flows."""
    a, b, c = (cluster[n] for n in "abc")
    fields = {"member": c_key, "last_aseq": None, "last_item": None}
    forged = call(b, "/admin/test/sign", {"room": room, "op": "kick", "fields": fields})
    entry = forged["entry"] if forged else None
    checks: list[Check] = [(entry is not None, "B signs a kick of C through the test-signing gate")]
    if entry is None:
        return checks
    for install, name in ((a, "A"), (c, "C")):
        row = wait_for(lambda i=install: _verdict(i, room, entry), SEEN_WAIT_S)
        dropped = bool(row) and row["state"] == "dropped" and FORGED_KICK_REASON in row["reason"]
        checks.append(
            (dropped, f"{name}'s log shows B's kick dropped: only the owner or a manager")
        )
    checks.append((_index_status(c, room) == "member", "C is still a member"))
    line = call(a, "/chat/send", {"room": room, "text": "after the forged kick"}, console=True)
    seen = line and wait_for(lambda: _lists(c, room, line["hash"]), SEEN_WAIT_S)
    checks.append((bool(seen), "A sends a line and C lists it"))
    return checks


def _real_kick(cluster: Cluster, room: str, c_key: str, ctx: dict) -> list[Check]:
    """Step 4: A's kick removes C from content but not from the log."""
    a, b, c = (cluster[n] for n in "abc")
    kicked = call(a, "/admin/kick", {"room": room, "member": c_key}, console=True)
    checks: list[Check] = [(kicked is not None, "A kicks C through the console")]
    if kicked is None:
        return checks
    removed = wait_for(lambda: _index_status(c, room) == "removed" or None, STATUS_WAIT_S)
    checks.append((bool(removed), "C's room shows removed"))
    gone = wait_for(lambda: set(_opted_in(b, room)) == ctx["staying"] or None, STATUS_WAIT_S)
    checks.append((bool(gone), "B's admin view no longer lists C"))
    time.sleep(NEW_SECOND_S)
    return checks + _missed_lines(cluster, room, ctx) + _file_after_kick(cluster, room)


def _missed_lines(cluster: Cluster, room: str, ctx: dict) -> list[Check]:
    """Step 4b: A's and B's lines after the kick reach each other but not C.

    A then signs a log entry. Once C holds it, C has synced with someone after the lines were
    out, so a line it doesn't list isn't merely late. This shows C's own side only: a kicked
    install stops asking. That others refuse to serve it is tests/sync/protocol/test_policy.py's.
    """
    a, b, c = (cluster[n] for n in "abc")
    by_a = call(a, "/chat/send", {"room": room, "text": "A, after the kick"}, console=True)
    by_b = call(b, "/chat/send", {"room": room, "text": "B, after the kick"})
    if not (by_a and by_b):
        return [(False, "A and B each send a line after the kick")]
    missed = ctx["missed"] = [by_a["hash"], by_b["hash"]]
    others = wait_for(
        lambda: _lists(b, room, missed[0]) and _lists(a, room, missed[1]), SEEN_WAIT_S
    )
    fields = {"room": room, "key": "name", "value": "After the kick"}
    newer = call(a, "/admin/setting", fields, console=True)
    synced = newer and wait_for(lambda: _verdict(c, room, newer["entry"]), STATUS_WAIT_S)
    time.sleep(STAYS_OUT_S)
    reply = call(c, "/chat/list", {"room": room, "limit": 200})
    got = {m["hash"] for m in reply["messages"]} if reply else set(missed)
    return [
        (bool(others), "A and B list each other's line from after the kick"),
        (bool(synced), "C's log still gets the entry A signs after those lines"),
        (not got & set(missed), "C lists neither line"),
    ]


def _folder(install: Install, room: str) -> Path:
    return Path(get_room(install.state_dir, room).folder)


def _has_file(install: Install, room: str, name: str, sha: str) -> bool | None:
    """True once the install's copy of `name` has the sha256 `sha`."""
    try:
        data = (_folder(install, room) / name).read_bytes()
    except OSError:
        return None
    return True if hashlib.sha256(data).hexdigest() == sha else None


def _write_file(install: Install, room: str, name: str, data: bytes) -> str:
    """Write `name` into the room folder through a temp outside it; returns its sha256."""
    temp = install.state_dir / "proof-write.tmp"
    temp.write_bytes(data)
    temp.replace(_folder(install, room) / name)
    return hashlib.sha256(data).hexdigest()


def _opted_in(install: Install, room: str) -> dict[str, bool]:
    """Member key -> whether they opted in to the room's mode, by the install's /admin/view."""
    view = call(install, "/admin/view", {"room": room}) or {}
    return {m["key"]: m["opted_in"] for m in view.get("members", [])}


def _mode_step(cluster: Cluster, room: str, ctx: dict) -> list[Check]:
    """Step 2 (spec 7.7a): after a move up, only the member who opted in runs at the new mode."""
    a, b, c = (cluster[n] for n in "abc")
    moved = call(a, "/admin/mode", {"room": room, "mode": "full_trust"}, console=True)
    checks: list[Check] = [(moved is not None, "A moves the room to Full trust")]

    def summary() -> dict | None:
        reply = call(c, "/admin/opt_in/summary", {"room": room})
        return reply if reply and reply["mode"] == "full_trust" else None

    shown = wait_for(summary, SEEN_WAIT_S)
    body = {"room": room, "summary": (shown or {}).get("hash"), "trust_confirm": True}
    opted = shown and call(c, "/admin/opt_in", body, console=True)
    checks.append((bool(opted), "C reads the summary and opts in to Full trust"))
    wanted = {ctx["b_key"]: False, ctx["c_key"]: True}
    for install, name in ((a, "A"), (b, "B")):
        shown = wait_for(
            lambda i=install: wanted.items() <= _opted_in(i, room).items() or None, SEEN_WAIT_S
        )
        checks.append((bool(shown), f"{name}'s admin view: C has opted in, B hasn't"))
    sha = _write_file(a, room, "mode.txt", b"after the mode change")
    got = wait_for(lambda: _has_file(c, room, "mode.txt", sha), FILE_WAIT_S)
    checks.append((got is not None, "C (opted in) gets A's mode.txt"))
    time.sleep(STAYS_OUT_S)
    checks.append((_has_file(b, room, "mode.txt", sha) is None, "B (not opted in) does not"))
    return checks


def _file_after_kick(cluster: Cluster, room: str) -> list[Check]:
    """Step 4b: file sync stops for the kicked C."""
    sha = _write_file(cluster["a"], room, "after-kick.txt", b"written after the kick")
    time.sleep(STAYS_OUT_S * 2)
    got = _has_file(cluster["c"], room, "after-kick.txt", sha)
    return [(got is None, "C gets no file after the kick")]


def _fresh_key() -> str:
    key = Ed25519PrivateKey.generate().public_key()
    return key.public_bytes(Encoding.Raw, PublicFormat.Raw).hex()


def _rotate_step(cluster: Cluster, room: str, ctx: dict) -> list[Check]:
    """Step 5: a rotate parented before the kick voids it; C resumes and catches up."""
    a, b, c = (cluster[n] for n in "abc")
    rows = (call(a, "/admin/log", {"room": room, "limit": 500}) or {}).get("rows", [])
    kicks = [r for r in rows if r["op"] == "kick" and r["state"] == "placed"]
    if not kicks:
        return [(False, "A's log shows the kick it signed")]
    parent, new_key = kicks[0]["parent"], _fresh_key()
    fields = {"parent": parent, "new_key": new_key}
    shown = call(a, "/admin/preview", {"room": room, "op": "rotate_owner_key", "fields": fields})
    voided = [v["hash"] for v in (shown or {}).get("voids", [])]
    listed = kicks[0]["hash"] in voided and bool(shown and shown["needs_dialog"])
    checks: list[Check] = [(listed, "A's preview lists the kick and needs a dialog")]
    body = {"room": room, "recovery_code": ctx["recovery_code"], "new_key": new_key}
    rotated = call(a, "/admin/rotate", {**body, "parent": parent}, console=True)
    checks.append((bool(rotated and rotated["recovery_code"]), "A rotates the owner key"))
    member = wait_for(lambda: _index_status(c, room) == "member" or None, ROTATE_WAIT_S)
    checks.append((bool(member), "C's room shows member again"))
    for line_hash, name in zip(ctx["missed"], "AB", strict=True):
        back = wait_for(lambda h=line_hash: _lists(c, room, h), ROTATE_WAIT_S)
        checks.append((bool(back), f"C catches up on {name}'s line from while it was out"))
    time.sleep(NEW_SECOND_S)
    line = call(b, "/chat/send", {"room": room, "text": "after the rotate"})
    seen = line and wait_for(lambda: _lists(c, room, line["hash"]), SEEN_WAIT_S)
    checks.append((bool(seen), "B sends a line and C lists it"))
    view = call(b, "/admin/view", {"room": room}) or {}
    keys = [m["key"] for m in view.get("members", [])]
    checks.append((ctx["c_key"] in keys, "B's admin view lists C as a member"))
    removed = wait_for(lambda: _index_status(a, room) == "removed" or None, STATUS_WAIT_S)
    checks.append((bool(removed), "A's room shows removed (its key isn't the owner now)"))
    return checks


def run(cluster: Cluster) -> list[Check]:
    """Steps 1 to 5; a failed step makes the later ones fail instead of running."""
    a, b, c = (cluster[n] for n in "abc")
    log = make_room(cluster, mode="secure")
    same = wait_for(lambda: converged([a, b, c], log), CONVERGE_WAIT_S)
    checks: list[Check] = [(same is not None, "A, B and C converge in a Secure room")]
    ctx = {
        "c_key": load_identity(c.state_dir).identity_public_key,
        "b_key": load_identity(b.state_dir).identity_public_key,
        "recovery_code": log.recovery_code,
    }
    ctx["staying"] = {load_identity(a.state_dir).identity_public_key, ctx["b_key"]}
    room = log.room
    steps = (
        ("mode", lambda: _mode_step(cluster, room, ctx)),
        ("forged kick", lambda: _forged_kick(cluster, room, ctx["c_key"])),
        ("kick", lambda: _real_kick(cluster, room, ctx["c_key"], ctx)),
        ("rotate", lambda: _rotate_step(cluster, room, ctx)),
    )
    for name, step in steps:
        if not all(ok for ok, _ in checks):
            return [*checks, (False, f"{name} step skipped: an earlier step failed")]
        checks += step()
    return checks
