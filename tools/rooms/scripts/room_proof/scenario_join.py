"""Scenario join: create a room, join it with a code and a unanimous vote, then with an override.

A creates "Proof room" (Full trust) and a code. C tries a wrong secret and is refused. B pairs,
reads the summary, needs the Full trust tick, and joins once A approves. C joins: A approves, C
still waits on B, B approves, C joins after pulling from B. With B stopped, D joins on A's
override, pulling the log from C. Last, A revokes the code and a new pair with it is refused.
Runs over direct links and, with --relay-only, over relays (U13b-2, goal 3a).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from installs import Check, Cluster, wait_for  # noqa: E402
from join_steps import (  # noqa: E402
    call,
    fingerprint_of,
    pair_and_confirm,
    read_summary,
    vote_on,
    wait_request,
    wait_stage,
)
from member_room import room_status  # noqa: E402
from proof_install import Install  # noqa: E402
from remote.calls import get_room  # noqa: E402

INSTALLS = ("a", "b", "c", "d")
CARD_WAIT_S = 60
JOINED_WAIT_S = 90
OVERRIDE_JOIN_WAIT_S = 120
ADMITTED_WAIT_S = 60
ONE_HOUR_S = 3600


def _is_text(value: object, needle: str) -> bool:
    """True when a call came back as an error text holding `needle`."""
    return isinstance(value, str) and needle.lower() in value.lower()


def _index_status(install: Install, room: str) -> str | None:
    entry = get_room(install.state_dir, room)
    return entry.status if entry else None


def _create(a: Install) -> tuple[list[Check], str | None, str | None]:
    """Step 1: A creates the room and a 1 h code."""
    made = call(a, "/join/create", {"name": "Proof room", "mode": "full_trust"})
    ok = isinstance(made, dict) and bool(made.get("recovery_code"))
    checks: list[Check] = [(ok, "A creates a Full trust room and is shown a recovery code")]
    if not ok:
        return checks, None, None
    room = made["room"]
    coded = call(a, "/join/codes/create", {"room": room, "expires_s": ONE_HOUR_S})
    checks.append((isinstance(coded, dict), "A makes a 1 hour code"))
    return checks, room, coded["code"] if isinstance(coded, dict) else None


def _wrong_secret(c: Install, code: str) -> list[Check]:
    """Step 2: the right public part with a wrong secret part is refused."""
    secret = code[-1]
    wrong = code[:-1] + ("0" if secret != "0" else "1")
    refused = call(c, "/join/pair", {"code": wrong}, timeout_s=90)
    return [(_is_text(refused, "secret part is wrong"), "C's wrong secret is refused")]


def _b_joins(cluster: Cluster, room: str, code: str) -> list[Check]:
    """Steps 3 and 4: B pairs, reads the summary, needs the tick, and joins on A's approval."""
    a, b = cluster["a"], cluster["b"]
    paired = call(b, "/join/pair", {"code": code}, timeout_s=90)
    summary = read_summary(b, room) if isinstance(paired, dict) else None
    owner = summary["members"][0] if summary else {}
    shown = bool(summary) and owner.get("fingerprint") == fingerprint_of(a)
    checks: list[Check] = [
        (shown and owner["label"] == "new", "B's summary names A as owner, labelled new"),
        (
            bool(summary) and bool(summary["full_trust_warning"]) and bool(summary["ip_notice"]),
            "the summary has the Full trust warning and the IP notice",
        ),
    ]
    body = {"room": room, "email": "b@example.com", "email_consent": True}
    refused = (
        call(b, "/join/confirm", {**body, "summary": summary["hash"], "trust_confirm": False})
        if summary
        else None
    )
    checks.append((_is_text(refused, "I know these people"), "B can't join without the tick"))
    sent = (
        call(b, "/join/confirm", {**body, "summary": summary["hash"], "trust_confirm": True})
        if summary
        else None
    )
    checks.append((isinstance(sent, dict) and sent["stage"] == "requested", "B's request is sent"))
    voted = vote_on(a, room, b, "approve")
    checks.append((isinstance(voted, dict), "A sees B's card and approves"))
    joined = wait_stage(b, room, "joined", JOINED_WAIT_S)
    checks.append((bool(joined), "B is joined"))
    member = wait_for(lambda: _index_status(b, room) == "member" or None, ADMITTED_WAIT_S)
    checks.append((bool(member), "B's room shows member"))
    return checks


def _c_joins(cluster: Cluster, room: str, code: str) -> list[Check]:
    """Step 5: C needs A and B; after A alone it still waits on B."""
    a, b, c = (cluster[n] for n in "abc")
    sent = pair_and_confirm(c, code)
    checks: list[Check] = [(sent == room, "C pairs and asks to join")]
    voted = vote_on(a, room, c, "approve")
    checks.append((isinstance(voted, dict), "A sees C's card and approves"))

    def waits_on_b() -> dict | None:
        reply = call(c, "/join/status", {"room": room})
        votes = reply.get("votes") if isinstance(reply, dict) else None
        waiting = [p["fingerprint"] for p in (votes or {}).get("waiting_on", [])]
        approved = [p["fingerprint"] for p in (votes or {}).get("approved", [])]
        ok = fingerprint_of(b) in waiting and fingerprint_of(a) in approved
        return reply if ok and reply["stage"] == "requested" else None

    checks.append((bool(wait_for(waits_on_b, JOINED_WAIT_S)), "C has A's approval and waits on B"))
    voted = vote_on(b, room, c, "approve")
    checks.append((isinstance(voted, dict), "B sees C's card and approves"))
    checks.append((bool(wait_stage(c, room, "joined", OVERRIDE_JOIN_WAIT_S)), "C is joined"))
    return checks


def _d_overrides(cluster: Cluster, room: str, code: str) -> list[Check]:
    """Step 6: B is off; A overrides D's request and D joins from C's log."""
    a, b, c, d = (cluster[n] for n in "abcd")
    b.stop()
    sent = pair_and_confirm(d, code)
    checks: list[Check] = [(sent == room, "D pairs and asks to join with B stopped")]
    card = wait_request(a, room, fingerprint_of(d), CARD_WAIT_S)
    waiting = {p["fingerprint"] for p in card["waiting_on"]} if card else set()
    both = {fingerprint_of(b), fingerprint_of(c)} <= waiting
    checks.append((both, "A's card for D waits on B and C"))
    voted = vote_on(a, room, d, "override")
    checks.append((isinstance(voted, dict), "A overrides"))
    checks.append((bool(wait_stage(d, room, "joined", OVERRIDE_JOIN_WAIT_S)), "D is joined"))

    def same_head() -> bool | None:
        mine, theirs = room_status(a, room), room_status(c, room)
        return True if mine and theirs and mine["row"]["head"] == theirs["row"]["head"] else None

    checks.append((bool(wait_for(same_head, ADMITTED_WAIT_S)), "C's log head matches A's"))
    return checks


def _revoke(cluster: Cluster, room: str, code: str) -> list[Check]:
    """Step 7: A revokes the code; a new pair with it from D's install is refused."""
    a, d = cluster["a"], cluster["d"]
    rows = call(a, "/join/codes", {"room": room})
    entry = rows["codes"][0]["code_entry"] if isinstance(rows, dict) and rows["codes"] else None
    revoked = entry and call(a, "/join/codes/revoke", {"room": room, "code_entry": entry})
    refused = call(d, "/join/pair", {"code": code}, timeout_s=90)
    return [
        (isinstance(revoked, dict) and revoked["closed_here"], "A revokes the code"),
        (isinstance(refused, str), "a new pair with the revoked code is refused"),
    ]


def run(cluster: Cluster) -> list[Check]:
    """Steps 1 to 7; a failed step makes the later ones fail instead of running."""
    checks, room, code = _create(cluster["a"])
    steps = (
        ("wrong secret", lambda: _wrong_secret(cluster["c"], code)),
        ("B joins", lambda: _b_joins(cluster, room, code)),
        ("C joins", lambda: _c_joins(cluster, room, code)),
        ("D override", lambda: _d_overrides(cluster, room, code)),
        ("revoke", lambda: _revoke(cluster, room, code)),
    )
    for name, step in steps:
        if not code or not all(ok for ok, _ in checks):
            return [*checks, (False, f"{name} step skipped: an earlier step failed")]
        checks += step()
    return checks
