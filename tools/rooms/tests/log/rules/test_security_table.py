"""Security table: who may do what, checked on a replayed linear log (spec 7.7 acceptance)."""

from dataclasses import dataclass

import pytest
from fakes.rules_script import (
    M1,
    M2,
    NODE,
    OWNER,
    RECOVERY,
    A,
    B,
    C,
    D,
    Script,
    recovery_key,
    recovery_sig,
)

from signal_rooms.log.rules import RoomRules


@dataclass(frozen=True)
class Ref:
    """The hash of the setup step at `index` (or the standard script's code if `index` is None)."""

    index: int | None = None


def S(author, op, **fields):
    """One step: who does what."""
    return (author, op, fields)


CODE = Ref()
BAD_PASS_SIG = "B" + "A" * 85 + "=="  # well-formed, but not the fake rules' good pass
GRANT_INVITE = S(OWNER, "grant", member=A, grant="invite")
BASE = [S(OWNER, "code_create")]  # setup step 0 in rows that need a second code


def _resolve(script, hashes, value):
    if isinstance(value, Ref):
        return script.code if value.index is None else hashes[value.index]
    return value


def run_row(setup, final, skip=frozenset()):
    """Replay `setup` on the standard script, then check `final` (dropping the setup steps at
    the indexes `skip` from its chain). Returns the rules' answer."""
    script, hashes = Script.standard(), []
    for author, op, fields in setup:
        fields = {k: _resolve(script, hashes, v) for k, v in fields.items()}
        hashes.append(script.add(author, op, **fields).hash)
    author, op, fields = final
    fields = {k: _resolve(script, hashes, v) for k, v in fields.items()}
    chain = frozenset(e.hash for e in script.entries) - {hashes[i] for i in skip}
    return script.try_(author, op, chain=chain, **fields)


KICK_A = S(OWNER, "kick", member=A)
SETTING = {"key": "name", "value": "X"}
SELF_OPT_IN = {"mode": "full_trust"}
TO_FULL_TRUST = S(OWNER, "mode_change", mode="full_trust")
BAD_SIG = recovery_sig(C)

ROWS = [
    # (row id, setup steps, final step, allowed)
    ("member kicks member", [], S(A, "kick", member=B), False),
    ("member kicks manager", [], S(A, "kick", member=M1), False),
    ("member kicks owner", [], S(A, "kick", member=OWNER), False),
    ("manager kicks manager", [], S(M1, "kick", member=M2), False),
    ("manager kicks member", [], S(M1, "kick", member=A), True),
    ("manager kicks owner", [], S(M1, "kick", member=OWNER), False),
    ("owner kicks manager", [], S(OWNER, "kick", member=M1), True),
    ("member promotes self", [], S(A, "promote", member=A), False),
    ("manager promotes member", [], S(M1, "promote", member=A), False),
    ("owner promotes member", [], S(OWNER, "promote", member=A), True),
    ("manager demotes manager", [], S(M1, "demote", member=M2), False),
    ("manager demotes owner", [], S(M1, "demote", member=OWNER), False),
    ("manager transfers", [], S(M1, "transfer", to=A), False),
    ("manager ends", [], S(M1, "end"), False),
    ("manager changes mode", [], S(M1, "mode_change", mode="chat_only"), False),
    ("member without grant makes a code", [], S(A, "code_create"), False),
    ("member with invite grant makes a code", [GRANT_INVITE], S(A, "code_create"), True),
    (
        "same member after the revoke makes a code",
        [GRANT_INVITE, S(OWNER, "revoke", member=A, grant="invite")],
        S(A, "code_create"),
        False,
    ),
    (
        "join via a granted member's code",
        [GRANT_INVITE, S(A, "code_create")],
        S(C, "join_request", via=Ref(1)),
        True,
    ),
    (
        "join via that member's code after the revoke",
        [GRANT_INVITE, S(A, "code_create"), S(OWNER, "revoke", member=A, grant="invite")],
        S(C, "join_request", via=Ref(1)),
        False,
    ),
    ("join via a revoked code", [*BASE, S(OWNER, "code_revoke", code_entry=Ref(0))],
     S(C, "join_request", via=Ref(0)), False),
    ("join via an expired code", [S(OWNER, "code_create", expires=200)],
     S(C, "join_request", via=Ref(0), ts=1000), False),
    ("join via a live code", [S(OWNER, "code_create", expires=200)],
     S(C, "join_request", via=Ref(0), ts=150), True),
    ("join via an invite hash", [S(OWNER, "invite", invitee=C)],
     S(C, "join_request", via=Ref(0)), False),
    ("plain member overrides", [S(C, "join_request", via=CODE)],
     S(A, "override", request=Ref(0)), False),
    ("approve_joins holder overrides",
     [S(OWNER, "grant", member=A, grant="approve_joins"), S(C, "join_request", via=CODE)],
     S(A, "override", request=Ref(1)), True),
    ("manager overrides", [S(C, "join_request", via=CODE)],
     S(M1, "override", request=Ref(0)), True),
    ("member changes a setting", [], S(A, "setting", **SETTING), False),
    ("settings-grant holder changes a setting",
     [S(OWNER, "grant", member=A, grant="settings")], S(A, "setting", **SETTING), True),
    ("manager clears with default powers", [], S(M1, "clear"), True),
    ("manager clears after powers are emptied",
     [S(OWNER, "manager_powers", member=M1, powers=[])], S(M1, "clear"), False),
    ("member opts in", [TO_FULL_TRUST], S(A, "opt_in", **SELF_OPT_IN), True),
    ("kicked member opts in", [TO_FULL_TRUST, KICK_A], S(A, "opt_in", **SELF_OPT_IN), False),
    ("opt_in above the room mode", [], S(A, "opt_in", **SELF_OPT_IN), False),
    ("re-admitted entry with the reinstate in its chain",
     [KICK_A, S(OWNER, "reinstate", member=A)], S(A, "device_rebind"), True),
    ("re-admitted entry on the kick, without the reinstate in its chain",
     [KICK_A, S(OWNER, "reinstate", member=A)], S(A, "device_rebind"), True),
    ("re-admitted entry without the kick or the reinstate in its chain",
     [KICK_A, S(OWNER, "reinstate", member=A)], S(A, "device_rebind"), False),
    ("join via the old owner's code after transfer", [S(OWNER, "transfer", to=A)],
     S(C, "join_request", via=CODE), False),
    ("code made before a demote, used after re-promote",
     [S(M1, "code_create"), S(OWNER, "demote", member=M1), S(OWNER, "promote", member=M1)],
     S(C, "join_request", via=Ref(0)), False),
    ("M1 kicks A, owner reinstates A", [S(M1, "kick", member=A)],
     S(OWNER, "reinstate", member=A), True),
    ("reinstate without the kick in its chain", [KICK_A],
     S(OWNER, "reinstate", member=A), False),
    ("join after the author's leave", [S(A, "leave")], S(A, "join_request", via=CODE), True),
    ("join without the author's leave in its chain", [S(A, "leave")],
     S(A, "join_request", via=CODE), False),
    ("M1 kicks A, M1 reinstates A", [S(M1, "kick", member=A)],
     S(M1, "reinstate", member=A), False),
    ("M1 sets name, owner sets name", [S(M1, "setting", **SETTING)],
     S(OWNER, "setting", **SETTING), True),
    ("rotate to a kicked key", [KICK_A], S(RECOVERY, "rotate_owner_key", new_key=A), False),
    ("rotate committing the signer's own key as the new recovery key", [],
     S(RECOVERY, "rotate_owner_key", new_key=D, recovery_key=recovery_key(RECOVERY)), False),
    ("rotate whose recovery key is its own new_key", [],
     S(RECOVERY, "rotate_owner_key", new_key=D, recovery_key=recovery_key(D)), False),
    ("recovery_commit of the owner's own identity key",
     [S(OWNER, "transfer", to=M1)],
     S(M1, "recovery_commit", recovery_key=recovery_key(M1)), False),
    ("owner recovery_commit when not pending", [], S(OWNER, "recovery_commit"), False),
    ("transfer with the current recovery key", [], S(OWNER, "transfer", to=A), True),
    ("transfer with another key's recovery_sig", [],
     S(OWNER, "transfer", to=A, recovery_sig=BAD_SIG), False),
    ("owner setting after end", [S(OWNER, "end")], S(OWNER, "setting", **SETTING), False),
    ("rotate by the recovery key", [], S(RECOVERY, "rotate_owner_key", new_key=D), True),
    ("rotate by a non-recovery key", [], S(C, "rotate_owner_key", new_key=D), False),
    ("invite_accept by the invitee", [S(OWNER, "invite", invitee=C)],
     S(C, "invite_accept", invite=Ref(0)), True),
    ("invite_accept by a non-invitee", [S(OWNER, "invite", invitee=C)],
     S(D, "invite_accept", invite=Ref(0)), False),
    ("join with a bad pass", [], S(C, "join_request", via=CODE, pass_sig=BAD_PASS_SIG), False),
    ("invite_accept with a bad pass", [S(OWNER, "invite", invitee=C)],
     S(C, "invite_accept", invite=Ref(0), pass_sig=BAD_PASS_SIG), False),
    ("invite_accept after expiry", [S(OWNER, "invite", invitee=C)],
     S(C, "invite_accept", invite=Ref(0), ts=100_000), False),
    ("approve by a member who was there", [S(C, "join_request", via=CODE)],
     S(A, "approve", request=Ref(0)), True),
    ("approve by a member who joined after the request",
     [S(C, "join_request", via=CODE), S(D, "join_request", via=CODE),
      S(OWNER, "override", request=Ref(1))],
     S(D, "approve", request=Ref(0)), False),
    ("new owner's setting before its recovery_commit",
     [S(OWNER, "transfer", to=M1)], S(M1, "setting", **SETTING), False),
    ("new owner's setting after its recovery_commit",
     [S(OWNER, "transfer", to=M1), S(M1, "recovery_commit")], S(M1, "setting", **SETTING), True),
]  # fmt: skip

# Rows whose final entry leaves out the setup steps at these indexes from its chain.
SKIP = {
    "re-admitted entry on the kick, without the reinstate in its chain": {1},
    "re-admitted entry without the kick or the reinstate in its chain": {0, 1},
    "reinstate without the kick in its chain": {0},
    "join without the author's leave in its chain": {0},
}


@pytest.mark.parametrize(
    ("row_id", "setup", "final", "allowed"), ROWS, ids=[row[0] for row in ROWS]
)
def test_role_rules(row_id, setup, final, allowed):
    assert (run_row(setup, final, SKIP.get(row_id, set())) is None) == allowed


def test_reinstate_with_endpoint_binds_the_old_device():
    script = Script.standard()
    script.add(OWNER, "kick", member=A)
    script.add(OWNER, "reinstate", member=A, endpoint=NODE)
    assert script.state.endpoints[A] == NODE


def test_default_rules_refuse_every_recovery_op():
    """A bare RoomRules() has no recovery hook wired, so it refuses every recovery-key op."""
    script = Script.standard()
    script.rules = RoomRules()
    assert script.try_(OWNER, "transfer", to=A, recovery_sig=recovery_sig(RECOVERY)) is not None
    assert script.try_(OWNER, "step_down") is not None
    assert script.try_(RECOVERY, "rotate_owner_key", new_key=D) is not None
