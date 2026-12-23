"""Who may run an ask, and with what: the security tables."""

from dataclasses import replace

import pytest
from fakes.rules_script import OWNER, A

from signal_rooms.agent.rules import (
    Access,
    Facts,
    Spend,
    consents,
    is_fresh,
    no_room,
    refusal,
    run_policy,
    signed_payer,
)
from signal_rooms.log.rules import RoomState

OW, M, B, X = ("0a" * 32, "0b" * 32, "0c" * 32, "0d" * 32)  # owner, manager, member, stranger
NOW = 1_000_000


def facts(own=B, access=None, payer=None, **changes) -> Facts:
    state = RoomState(
        "ab" * 32,
        created=True,
        owner=OW,
        members={OW: 0, M: 1, B: 2},
        managers={M: 1},
        mode="full_trust",
        settings={} if payer is None else {"payer": payer},
    )
    made = Facts(own, state, True, False, access or Access((), False, True, 1), (), (), NOW)
    return replace(made, **changes)


def payer(runs_on="asker", member=None, include=(), exclude=()) -> dict:
    return {
        "runs_on": runs_on,
        "member": member,
        "include": list(include),
        "exclude": list(exclude),
    }


def unset(signed: bool) -> Facts:
    return facts(access=Access((), False, None, 1), signed_payer=signed)


def chat_only(key: str) -> Facts:
    made = facts()
    return replace(made, state=replace(made.state, member_modes={key: "chat_only"}))


# (case, facts, asker, may it run). The runner is B unless the facts say otherwise.
MAY = [
    ("own ask", facts(), B, True),
    ("own ask without consent", facts(access=Access((), False, False, 1)), B, True),
    ("other, consented", facts(payer=payer("member", M), own=M), OW, True),
    ("asker chat only", chat_only(OW), OW, False),
    ("we are chat only", chat_only(B), B, False),
    ("never a member", facts(payer=payer("member", M), own=M), X, False),
    ("no facts", None, B, False),
    ("can't post", facts(can_post=False), B, False),
    ("asker pays, not us", facts(), OW, False),
    ("owner pays, we aren't", facts(payer=payer("owner")), B, False),
    ("owner pays, we are", facts(own=OW, payer=payer("owner")), B, True),
    ("a plain member named", facts(payer=payer("member", B)), OW, False),
    ("a leaver named falls back", facts(payer=payer("member", X)), B, True),
    ("include left entirely", facts(payer=payer(include=[X])), B, False),
    ("asker excluded, we pay", facts(payer=payer(exclude=[OW])), OW, True),
    ("asker excluded, pays own", facts(payer=payer(exclude=[B])), B, False),
    (
        "consent unset",
        replace(unset(False), state=facts(payer=payer(exclude=[OW])).state),
        OW,
        False,
    ),
    (
        "unset but signed",
        replace(unset(True), state=facts(payer=payer(exclude=[OW])).state),
        OW,
        True,
    ),
]


@pytest.mark.parametrize(("case", "given", "asker", "may"), MAY, ids=[m[0] for m in MAY])
def test_who_may_run(case, given, asker, may):
    assert (refusal(given, asker) is None) is may


CAPS = [
    ("second unfinished of theirs", (OW,), (), OW),
    ("four others unfinished", (M, M, X, X), (), OW),
    ("13th of theirs", (), [(OW, NOW - 60)] * 12, OW),
    ("31st in the room", (), [(M, NOW - 60)] * 30, OW),
    ("fourth of ours", (B, B, B), (), B),
]


@pytest.mark.parametrize(("case", "unfinished", "spent", "asker"), CAPS, ids=[c[0] for c in CAPS])
def test_run_caps(case, unfinished, spent, asker):
    full = facts(unfinished=unfinished, spent=tuple(Spend(*s) for s in spent))
    assert no_room(full, asker) is not None
    assert no_room(facts(), asker) is None


def test_old_and_far_ahead_asks_are_not_taken():
    assert is_fresh(NOW, NOW)
    assert not is_fresh(NOW - 960, NOW) and not is_fresh(NOW + 360, NOW)


def test_contribute_beats_the_signature():
    assert consents(None, True) and not consents(False, True) and consents(True, False)


@pytest.mark.parametrize("rejoined", [False, True])
def test_a_payer_signature_from_before_a_rejoin_doesnt_count(rejoined):
    from fakes.agreed_room import Room

    room = Room()
    room.join(A)
    room.add(OWNER, "promote", member=A)
    value = payer("asker")
    room.add(A, "setting", key="payer", value=value)
    if rejoined:
        room.add(OWNER, "kick", member=A)
        room.join(A)
    log = {r.hash: r for r in room.dag.verified()}
    assert signed_payer(room.view(), log, A) is not rejoined


@pytest.mark.parametrize(
    ("asker_mode", "asker", "mode", "picks", "full_auto"),
    [
        ("read_only_agent", OW, "read_only_agent", (), False),
        ("secure", OW, "secure", ("Read",), False),
        ("full_trust", B, "full_trust", ("Read",), True),
    ],
)
def test_policy_is_the_lower_of_both(asker_mode, asker, mode, picks, full_auto):
    made = facts(access=Access(("Read",), True, True, 1))
    made = replace(made, state=replace(made.state, member_modes={asker: asker_mode}))
    policy = run_policy(made, asker)
    assert (policy.mode, policy.picks, policy.full_auto) == (mode, picks, full_auto)
