"""Tests for the log entry catalogue: every op builds, bad entries are refused."""

import pytest

from signal_rooms.checks import keys
from signal_rooms.log.entries import OPS, EntryError, EntryHeader, make_entry_body, validate_entry

H1, H2, H3 = "a1" * 32, "b2" * 32, "c3" * 32
KEY, NODE = "d4" * 32, "e5" * 32
TS = 1_800_000_000
RKEY = {"alg": "ed25519", "v": 1, "public_key": KEY}
SIG = "A" * 86 + "=="  # 64 zero bytes, canonical base64
RSIG = {**RKEY, "sig": SIG}
PAYER = {"runs_on": "owner", "member": None, "include": [], "exclude": []}

SAMPLES = {
    "create": {"name": "Team", "mode": "secure", "recovery_key": RKEY, "endpoint": NODE},
    "join_request": {
        "endpoint": NODE,
        "name": "Bo",
        "summary": H1,
        "mode": "secure",
        "via": H2,
        "pass_sig": SIG,
    },
    "approve": {"request": H1},
    "deny": {"request": H1},
    "override": {"request": H1},
    "invite": {"invitee": KEY, "name": "Bo", "expires": TS + 60, "pass_key": KEY},
    "invite_accept": {
        "invite": H1,
        "endpoint": NODE,
        "name": "Bo",
        "summary": H2,
        "mode": "secure",
        "pass_sig": SIG,
    },
    "code_create": {"code": H1, "expires": TS + 60, "pass_key": KEY},
    "code_revoke": {"code_entry": H1},
    "kick": {"member": KEY, "last_aseq": 4, "last_item": H1},
    "reinstate": {"member": KEY},
    "leave": {"last_aseq": 4, "last_item": H1},
    "device_rebind": {"endpoint": NODE},
    "grant": {"member": KEY, "grant": "invite"},
    "revoke": {"member": KEY, "grant": "settings"},
    "promote": {"member": KEY},
    "demote": {"member": KEY},
    "manager_powers": {"member": KEY, "powers": ["invite", "clear"]},
    "transfer": {"to": KEY, "stay_manager": True, "recovery_sig": RSIG},
    "step_down": {"stay_manager": False, "recovery_sig": RSIG},
    "recovery_commit": {"recovery_key": RKEY},
    "rotate_owner_key": {
        "new_key": KEY,
        "last_aseq": None,
        "last_item": None,
        "recovery_key": RKEY,
    },
    "mode_change": {"mode": "chat_only"},
    "opt_in": {"mode": "full_trust"},
    "setting": {"key": "name", "value": "New name"},
    "clear": {},
    "end": {},
    "dm_join": {"endpoint": NODE, "name": "Bo"},
    "dm_folder": {"on": True},
}

SPEC_OPS = {
    *("create", "join_request", "approve", "override", "invite", "kick", "leave"),
    *("code_create", "code_revoke", "grant", "revoke", "promote", "demote", "transfer"),
    *("rotate_owner_key", "step_down", "mode_change", "opt_in", "setting", "clear", "end"),
}


def build(op, changes):
    """A valid body for `op` with `changes` applied (a value of KILL removes the key)."""
    header = EntryHeader(None, None, 1, TS) if op == "create" else EntryHeader(H3, H2, 2, TS)
    body = {**SAMPLES[op], "room": header.room, "parent": header.parent}
    body |= {"seq": header.seq, "ts": header.ts, "op": op}
    for name, value in changes.items():
        body.pop(name, None) if value is KILL else body.__setitem__(name, value)
    return body


KILL = object()


def test_every_spec_op_has_a_schema_and_none_has_role():
    assert set(SPEC_OPS) <= set(OPS)
    assert set(SAMPLES) == set(OPS)
    for schema in OPS.values():
        assert "role" not in schema.required and "role" not in schema.optional


@pytest.mark.parametrize("op", sorted(OPS))
def test_every_op_builds_from_its_sample(op):
    header = EntryHeader(None, None, 1, TS) if op == "create" else EntryHeader(H3, H2, 2, TS)
    body = make_entry_body(op, header, SAMPLES[op])
    assert validate_entry(body) == body and body["op"] == op


BAD = {
    "unknown op": ("approve", {"op": "bless"}),
    "extra field": ("approve", {"nope": 1}),
    "missing field": ("approve", {"request": KILL}),
    "role field": ("promote", {"role": "manager"}),
    "create with parent": ("create", {"parent": H1}),
    "create seq 2": ("create", {"seq": 2}),
    "kick without room": ("kick", {"room": None}),
    "seq 0": ("approve", {"seq": 0}),
    "seq True": ("approve", {"seq": True}),
    "negative ts": ("approve", {"ts": -1}),
    "invite over 24h": ("invite", {"expires": TS + 24 * 3600 + 1}),
    "code already expired": ("code_create", {"expires": TS - 1}),
    "kick only last_aseq": ("kick", {"last_item": None}),
    "recovery alg ed448": ("recovery_commit", {"recovery_key": {**RKEY, "alg": "ed448"}}),
    "recovery sig 63 bytes": (
        "transfer",
        {"recovery_sig": {**RSIG, "sig": "A" * 84}},
    ),
    "weak device key": ("device_rebind", {"endpoint": "00" * 32}),
    "weak recovery key": ("create", {"recovery_key": {**RKEY, "public_key": "01" + "00" * 31}}),
    "duplicate power": ("manager_powers", {"powers": ["clear", "clear"]}),
    "model with a space": ("setting", {"key": "model", "value": "a b"}),
    "member payer without member": (
        "setting",
        {"key": "payer", "value": {**PAYER, "runs_on": "member"}},
    ),
    "name with bidi override": ("create", {"name": "Te‮am"}),
}


@pytest.mark.parametrize(("op", "changes"), BAD.values(), ids=BAD.keys())
def test_bad_entries_are_refused(op, changes):
    with pytest.raises(EntryError):
        validate_entry(build(op, changes))


def test_payer_lists_run_no_curve_check(monkeypatch):
    # They only name members, and up to 512 checks an entry let one reply hold a room's lock.
    checked = []
    monkeypatch.setattr(keys, "public_key_problem", checked.append)
    include, exclude = ([f"{base + i:064x}" for i in range(256)] for base in (0, 256))
    payer = {"runs_on": "member", "member": KEY, "include": include, "exclude": exclude}
    validate_entry(build("setting", {"key": "payer", "value": payer}))
    assert checked == []
    validate_entry(build("device_rebind", {}))  # a key that enters here is still checked
    assert checked == [bytes.fromhex(NODE)]
