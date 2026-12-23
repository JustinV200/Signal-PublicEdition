"""Scenario report: join reports go only after joining, and opt-in parts only while ticked.

A creates a Secure room and a code; B pairs and confirms. Nothing of B's reaches A until A
approves. Then both see each other's report, B's typed information appears on A only while B has
it ticked, and A's copy never holds B's join email. Runs over direct links and, with
--relay-only, over relays (U15).
"""

import json
import sys
import time
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from installs import Check, Cluster, wait_for  # noqa: E402
from join_steps import (  # noqa: E402
    EMAIL,
    call,
    key_of,
    pair_and_confirm,
    vote_on,
    wait_stage,
)
from proof_install import Install  # noqa: E402

INSTALLS = ("a", "b")
QUIET_S = 15
JOINED_WAIT_S = 90
FIRST_REPORT_WAIT_S = 120  # the first collection is slow
TICK_WAIT_S = 90  # the receiver takes one report a minute
INFORMATION = "I can test on a Linux box."


def _report_of(reader: Install, room: str, author: str) -> dict | None:
    """The report `reader` holds from the member with key `author`, or None."""
    reply = call(reader, "/report/list", {"room": room})
    rows = reply["reports"] if isinstance(reply, dict) else []
    return next((row["report"] for row in rows if row["key"] == author), None)


def _wait_report(
    reader: Install, room: str, author: str, ok: Callable[[dict], bool], timeout_s: float
) -> dict | None:
    """The author's report on `reader` once it satisfies `ok` (None if it doesn't in time)."""

    def probe() -> dict | None:
        report = _report_of(reader, room, author)
        return report if report is not None and ok(report) else None

    return wait_for(probe, timeout_s)


def _join(a: Install, b: Install) -> tuple[list[Check], str | None]:
    """Steps 1 and 2: nothing before the approval, both reports after it."""
    made = call(a, "/join/create", {"name": "Proof room", "mode": "secure"})
    if not isinstance(made, dict):
        return [(False, f"A creates a Secure room: {made}")], None
    room = made["room"]
    coded = call(a, "/join/codes/create", {"room": room, "expires_s": 3600})
    sent = pair_and_confirm(b, coded["code"]) if isinstance(coded, dict) else None
    checks: list[Check] = [(sent == room, "B pairs and asks to join")]
    time.sleep(QUIET_S)
    listed = call(a, "/report/list", {"room": room})  # a refusal mustn't pass as "no report"
    quiet = isinstance(listed, dict) and all(r["key"] != key_of(b) for r in listed["reports"])
    checks.append((quiet, f"A holds no report of B's after {QUIET_S} s of waiting to join"))
    voted = vote_on(a, room, b, "approve")
    checks.append((isinstance(voted, dict), "A approves B"))
    checks.append((bool(wait_stage(b, room, "joined", JOINED_WAIT_S)), "B is joined"))
    for reader, author, text in ((a, b, "A lists B's report"), (b, a, "B lists A's report")):
        report = _wait_report(reader, room, key_of(author), lambda _: True, FIRST_REPORT_WAIT_S)
        ok = bool(report) and bool(report["computer"]["os"]) and report["opt_in"] == {}
        checks.append((ok, f"{text}, with an OS and nothing opt-in"))
    return checks, room


def _ticks(a: Install, b: Install, room: str) -> list[Check]:
    """Steps 3 to 6: saved unticked stays home; ticked arrives; unticked is taken back."""
    author = key_of(b)
    body = {"room": room, "information": INFORMATION}
    saved = call(b, "/report/opt-in", body)
    time.sleep(QUIET_S)
    held = _report_of(a, room, author)
    checks: list[Check] = [
        (isinstance(saved, dict), "B saves information without ticking it"),
        (bool(held) and held["opt_in"] == {}, "A still sees nothing opt-in"),
    ]
    call(b, "/report/opt-in", {"room": room, "ticked": ["information"]})
    shown = {"information": INFORMATION}
    ticked = _wait_report(a, room, author, lambda r: r["opt_in"] == shown, TICK_WAIT_S)
    checks.append((bool(ticked), "B ticks it and A sees exactly that part"))
    call(b, "/report/opt-in", {"room": room, "ticked": []})
    gone = _wait_report(a, room, author, lambda r: r["opt_in"] == {}, TICK_WAIT_S)
    checks.append((bool(gone), "B unticks it and A's copy loses it"))
    clean = bool(ticked) and EMAIL not in json.dumps([ticked, gone])
    checks.append((clean, "A's copy never holds B's join email"))
    return checks


def run(cluster: Cluster) -> list[Check]:
    """Steps 1 to 6; a failed join skips the tick steps."""
    a, b = cluster["a"], cluster["b"]
    checks, room = _join(a, b)
    if room is None or not all(ok for ok, _ in checks):
        return [*checks, (False, "tick steps skipped: an earlier step failed")]
    return checks + _ticks(a, b, room)
