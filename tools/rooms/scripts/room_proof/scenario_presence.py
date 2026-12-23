"""Scenario presence: online state, typing and read receipts between three real installs.

A owns a Chat-only room with B and C. All see each other online; A's typing shows on B and goes
away; B's reading shows on A live and on C (which was off) from the stored batch; with receipts
off B sends and sees none; a stopped B shows offline with a last seen. People are checked by
key, since this fake room names every joiner "Joiner".
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from installs import Check, Cluster, wait_for  # noqa: E402
from join_steps import key_of  # noqa: E402
from member_room import call, converged, make_room, room_status  # noqa: E402
from proof_install import Install  # noqa: E402

INSTALLS = ("a", "b", "c")
CONVERGE_WAIT_S = 90
ONLINE_WAIT_S = 60
SEEN_WAIT_S = 60
TYPING_LIMIT_S = 1.0
TYPING_RELAY_LIMIT_S = 3.0
TYPING_WAIT_S = 10
CLEAR_AFTER_SEND_S = 2.0
EXPIRY_S = (4.0, 8.0)  # typing must go away between these after the last frame
LIVE_RECEIPT_S = 3.0
BATCH_WAIT_S = 30
LATE_SEEN_S = 90
QUIET_S = 15
OFFLINE_WAIT_S = 60
POLL_S = 0.05


def _view(install: Install, room: str) -> dict | None:
    return call(install, "/presence/view", {"room": room})


def _member(install: Install, room: str, other: Install) -> dict:
    """`other`'s row in `install`'s view ({} while there is none)."""
    view = _view(install, room) or {"members": []}
    return next((m for m in view["members"] if m["key"] == key_of(other)), {})


def _typing(install: Install, room: str) -> list[str] | None:
    view = _view(install, room)
    return None if view is None else view["typing"]["keys"]


def _read_up_to(install: Install, room: str, reader: Install) -> str | None:
    """The hash of the chat message `install` shows `reader` under."""
    view = _view(install, room) or {"seen": {"chat": []}}
    key = key_of(reader)
    return next((row["hash"] for row in view["seen"]["chat"] if key in row["readers"]), None)


def _say(sender: Install, reader: Install, room: str, text: str) -> str:
    """`sender` posts a line and `reader` lists it; its hash ("" if it didn't arrive)."""
    sent = call(sender, "/chat/send", {"room": room, "text": text}, console=True)

    def listed() -> bool | None:
        reply = call(reader, "/chat/list", {"room": room, "limit": 200})
        return True if reply and any(m["hash"] == sent["hash"] for m in reply["messages"]) else None

    return sent["hash"] if sent and wait_for(listed, SEEN_WAIT_S) else ""


def _type(install: Install, room: str) -> None:
    call(install, "/presence/typing", {"room": room, "typing": True}, console=True)


def _shows_typing(install: Install, room: str, who: Install, timeout_s: float) -> bool:
    key = key_of(who)
    shows = lambda: True if key in (_typing(install, room) or []) else None  # noqa: E731
    return wait_for(shows, timeout_s, POLL_S) is not None


def _stops_typing(install: Install, room: str, timeout_s: float) -> bool:
    quiet = lambda: True if _typing(install, room) == [] else None  # noqa: E731
    return wait_for(quiet, timeout_s, POLL_S) is not None


def _typing_checks(cluster: Cluster, room: str) -> list[Check]:
    a, b = cluster["a"], cluster["b"]
    limit = TYPING_RELAY_LIMIT_S if cluster.options.relay_only else TYPING_LIMIT_S
    items = room_status(b, room)["row"]["items"]
    started = time.monotonic()
    _type(a, room)
    shown = _shows_typing(b, room, a, TYPING_WAIT_S)
    took = time.monotonic() - started
    print(f"typing showed on B after {took:.2f} s")
    gone = _stops_typing(b, room, EXPIRY_S[1])
    lasted = time.monotonic() - started
    unchanged = room_status(b, room)["row"]["items"] == items
    _type(a, room)
    again = _shows_typing(b, room, a, TYPING_WAIT_S)
    sent = call(a, "/chat/send", {"room": room, "text": "typed this"}, console=True)
    cleared = bool(sent) and _stops_typing(b, room, CLEAR_AFTER_SEND_S)
    return [
        (shown and took <= limit, f"B shows A typing in {took:.2f} s (limit {limit} s)"),
        (gone and EXPIRY_S[0] <= lasted <= EXPIRY_S[1], f"typing goes away after {lasted:.1f} s"),
        (unchanged, "typing added no items"),
        (again and cleared, "sending a line clears A's typing on B within 2 s"),
    ]


def _receipt_checks(cluster: Cluster, room: str) -> list[Check]:
    a, b, c = cluster["a"], cluster["b"], cluster["c"]
    line = _say(a, b, room, "read me")
    c.stop()
    items = room_status(a, room)["row"]["items"]
    read = {"room": room, "thread": "chat", "hash": line}
    call(b, "/presence/read", read, console=True)
    live = wait_for(
        lambda: True if _read_up_to(a, room, b) == line else None, LIVE_RECEIPT_S, POLL_S
    )
    stored = wait_for(
        lambda: True if room_status(a, room)["row"]["items"] > items else None, BATCH_WAIT_S
    )
    c.start(cluster.options.relay_only)
    late = wait_for(lambda: True if _read_up_to(c, room, b) == line else None, LATE_SEEN_S)
    call(b, "/presence/settings", {"receipts": False}, console=True)
    newer = _say(a, b, room, "not to be seen")
    reply = call(b, "/presence/read", {**read, "hash": newer}, console=True)
    time.sleep(QUIET_S)
    own = _view(b, room)
    return [
        (live is not None, "A shows B as having read the line within 3 s"),
        (stored is not None, "B's stored receipt batch reaches A"),
        (late is not None, "C, off at the time, shows B's mark after it starts"),
        (
            bool(newer) and reply == {"moved": False} and _read_up_to(a, room, b) == line,
            "receipts off: A still shows B on the old line",
        ),
        (own is not None and own["seen"] == {"chat": [], "agent": []}, "receipts off: B sees none"),
    ]


def _offline_check(cluster: Cluster, room: str) -> Check:
    a, b = cluster["a"], cluster["b"]
    b.stop()

    def offline() -> bool | None:
        row = _member(a, room, b)
        return True if row.get("online") is False and row.get("last_seen") else None

    found = wait_for(offline, OFFLINE_WAIT_S)
    return (found is not None, "A shows B offline with a last seen")


def run(cluster: Cluster) -> list[Check]:
    """The presence checks, in the order of the scenario description."""
    a, b, c = (cluster[n] for n in "abc")
    log = make_room(cluster, mode="chat_only")
    same = wait_for(lambda: converged([a, b, c], log), CONVERGE_WAIT_S)
    checks: list[Check] = [(same is not None, "A, B and C converge in a Chat-only room")]
    if same is None:
        return checks

    def all_online() -> bool | None:
        return True if all(_member(a, log.room, m).get("online") for m in (b, c)) else None

    online = wait_for(all_online, ONLINE_WAIT_S)
    checks.append((online is not None, "A shows B and C online"))
    if online is None:
        return checks
    checks += _typing_checks(cluster, log.room)
    checks += _receipt_checks(cluster, log.room)
    checks.append(_offline_check(cluster, log.room))
    return checks
