"""Scenario invite: invite a person by name, who must accept the card before the vote.

A creates S, B joins S with a code. A creates a second room R and finds B in `people` (they
share S). A invites B; B's card arrives over rpc in S; B accepts (the inviter's daemon signs
the pass), the summary labels A as known, B confirms, A approves, B is joined. A second accept
fails because the card is gone. Runs over direct links and, with --relay-only, over relays
(U13b-3).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from installs import Check, Cluster, wait_for  # noqa: E402
from join_steps import (  # noqa: E402
    call,
    fingerprint_of,
    key_of,
    pair_and_confirm,
    read_summary,
    vote_on,
    wait_stage,
)

INSTALLS = ("a", "b")
CARD_WAIT_S = 30
JOINED_WAIT_S = 90
PEOPLE_WAIT_S = 60


def _join_shared(a, b) -> tuple[list[Check], str | None]:
    """A makes S and a code, B joins S; returns the checks and S."""
    made = call(a, "/join/create", {"name": "Shared room", "mode": "full_trust"})
    shared = made["room"] if isinstance(made, dict) else None
    coded = shared and call(a, "/join/codes/create", {"room": shared})
    sent = pair_and_confirm(b, coded["code"]) if isinstance(coded, dict) else None
    approved = sent and vote_on(a, shared, b, "approve")
    joined = bool(approved) and wait_stage(b, shared, "joined", JOINED_WAIT_S)
    return [(bool(joined), "B joins the shared room S with a code")], shared


def _invite(a, b) -> list[Check]:
    """A makes R, invites B by name; B accepts and joins after A's approval."""
    made = call(a, "/join/create", {"name": "Second room", "mode": "secure"})
    room = made["room"] if isinstance(made, dict) else None
    if not room:
        return [(False, "A creates the second room R")]
    checks: list[Check] = [(True, "A creates the second room R")]

    def b_listed() -> dict | None:
        reply = call(a, "/join/invite/people", {"room": room})
        people = reply["people"] if isinstance(reply, dict) else []
        return next((p for p in people if p["key"] == key_of(b)), None)

    person = wait_for(b_listed, PEOPLE_WAIT_S)
    checks.append((bool(person), "A's invite list shows B (they share S)"))
    sent = person and call(a, "/join/invite", {"room": room, "invitee": person["key"]})
    checks.append((isinstance(sent, dict) and sent["delivered"], "A invites B and the card goes"))
    if not isinstance(sent, dict):
        return checks

    def card() -> dict | None:
        reply = call(b, "/join/invites", {})
        return next((c for c in reply["invites"] if c["invite"] == sent["invite"]), None)

    shown = wait_for(card, CARD_WAIT_S)
    checks.append((bool(shown), "B's invites show the card"))
    accepted = shown and call(b, "/join/invites/accept", {"invite": sent["invite"]}, timeout_s=30)
    checks.append((isinstance(accepted, dict), "B accepts and the inviter signs a pass"))
    summary = read_summary(b, room) if isinstance(accepted, dict) else None
    owner = summary["members"][0] if summary else {}
    known = owner.get("label_text", "").startswith("known: you share Shared room")
    checks.append((known and owner["fingerprint"] == fingerprint_of(a), "B's summary knows A"))
    body = {"room": room, "email": "b@example.com", "email_consent": True, "trust_confirm": True}
    asked = summary and call(b, "/join/confirm", {**body, "summary": summary["hash"]})
    checks.append((isinstance(asked, dict), "B confirms and the invite_accept goes out"))
    voted = vote_on(a, room, b, "approve")
    checks.append((isinstance(voted, dict), "A sees B's card and approves"))
    checks.append((bool(wait_stage(b, room, "joined", JOINED_WAIT_S)), "B is joined to R"))
    again = call(b, "/join/invites/accept", {"invite": sent["invite"]})
    checks.append((isinstance(again, str), "a second accept is refused"))
    return checks


def run(cluster: Cluster) -> list[Check]:
    """Steps 1 and 2; a failed first step skips the second."""
    a, b = cluster["a"], cluster["b"]
    checks, shared = _join_shared(a, b)
    if not shared or not all(ok for ok, _ in checks):
        return [*checks, (False, "invite step skipped: B didn't join S")]
    return [*checks, *_invite(a, b)]
