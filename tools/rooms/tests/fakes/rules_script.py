"""Builds linear test logs for the rules: one chain of entries, replayed through RoomRules.

`Script.add` validates each entry against the real catalogue, asserts the rules allow it and
applies it, so a test's setup can't silently drift from the rules. `try_` only checks.
"""

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from fakes.join_pass import PASS_PUB

from signal_rooms.log import validate_entry
from signal_rooms.log.recovery.voided import voided
from signal_rooms.log.rules import Hooks, RoomRules

# Made-up member keys, lowest first. Each must be a point on the curve (checks/keys.py), so not
# every repeated byte will do.
OWNER, M1, M2, A, B, C, D, RECOVERY, RECOVERY2 = (
    byte * 32 for byte in ("01", "03", "06", "09", "0a", "0b", "0c", "10", "11")
)
NODE = "ee" * 32
ZERO_HASH = "00" * 32
SIG = "A" * 86 + "=="  # 64 zero bytes, canonical base64 (U09 checks real signatures)


def recovery_key(public_key: str) -> dict:
    """A recovery key commit for `public_key`."""
    return {"alg": "ed25519", "v": 1, "public_key": public_key}


def recovery_sig(public_key: str) -> dict:
    """A recovery signature shaped as the schema wants, claiming to be from `public_key`."""
    return {**recovery_key(public_key), "sig": SIG}


def fake_recovery(state, entry) -> str | None:
    """Pass when the claimed signer is the current recovery key; never checks signature bytes."""
    signer = entry.body.get("recovery_sig", {}).get("public_key", entry.author)
    current = (state.recovery_key or {}).get("public_key")
    return None if signer == current else "not signed by the current recovery key"


def fake_join_pass(pass_key, author, body) -> str | None:
    """Pass when the entry's pass_sig is the all-zero SIG; never checks signature bytes."""
    return None if body["pass_sig"] == SIG else "the join pass doesn't match its code or invite"


FAKE_HOOKS = Hooks(recovery=fake_recovery, join_pass=fake_join_pass, voided=voided)


@dataclass(frozen=True)
class ScriptEntry:
    """An entry in a linear log; `chain` holds its strict ancestors' hashes."""

    hash: str
    author: str
    body: dict[str, Any]
    chain: frozenset[str]

    def saw(self, entry_hash: str) -> bool:
        return entry_hash in self.chain

    # A linear log: what an entry could have seen is what it was signed on.
    came_after = is_newer_than = sits_on = saw

    def sits_on_vote(self, request: str) -> bool:
        return False  # on a linear log a vote on `request` is above it, so `saw` already answers

    def also_approved(self, request: str) -> bool:
        return False  # on a linear log their approve is already counted


# What a fake joiner confirmed: the top mode, so it is admitted at whatever the room's mode is.
CONFIRMED_MODE = "full_trust"


def defaults(op: str, ts: int) -> dict[str, Any]:
    """Fields tests rarely care about, by op."""
    join = {"endpoint": NODE, "name": "N", "summary": ZERO_HASH, "pass_sig": SIG,
            "mode": CONFIRMED_MODE}  # fmt: skip
    return {
        "join_request": join,
        "invite_accept": {**join, "name": "N"},
        "code_create": {"code": ZERO_HASH, "expires": ts + 3600, "pass_key": PASS_PUB},
        "invite": {"name": "N", "expires": ts + 3600, "pass_key": PASS_PUB},
        "kick": {"last_aseq": None, "last_item": None},
        "leave": {"last_aseq": None, "last_item": None},
        "transfer": {"stay_manager": True, "recovery_sig": recovery_sig(RECOVERY)},
        "step_down": {"stay_manager": True, "recovery_sig": recovery_sig(RECOVERY)},
        "recovery_commit": {"recovery_key": recovery_key(RECOVERY2)},
        "rotate_owner_key": {
            "last_aseq": None,
            "last_item": None,
            "recovery_key": recovery_key(RECOVERY2),
        },
        "device_rebind": {"endpoint": NODE},
        "setting": {"key": "name", "value": "New name"},
    }.get(op, {})


class Script:
    """A linear log being built and replayed; `.state` is the state after the last entry."""

    def __init__(self, rules: RoomRules | None = None) -> None:
        self.rules = rules or RoomRules(FAKE_HOOKS)
        self.state = self.rules.empty("room")
        self.entries: list[ScriptEntry] = []
        self.code: str | None = None  # hash of the owner's standing join code (standard())

    def _entry(
        self, author: str, op: str, chain: frozenset[str] | None, fields: dict
    ) -> ScriptEntry:
        step = len(self.entries)
        ts = fields.pop("ts", 100 + step)
        seq = 1 + sum(1 for e in self.entries if e.author == author)
        parent = self.entries[-1].hash if self.entries else None
        body = {**defaults(op, ts), **fields}
        body |= {"room": self.entries[0].hash if parent else None, "parent": parent}
        body |= {"seq": 1 if op == "create" else seq, "ts": ts, "op": op}
        validate_entry(body)
        digest = hashlib.sha256(json.dumps([author, body], sort_keys=True).encode()).hexdigest()
        ancestors = frozenset(e.hash for e in self.entries) if chain is None else chain
        return ScriptEntry(digest, author, body, ancestors)

    def try_(self, author: str, op: str, chain: frozenset[str] | None = None, **fields):
        """Check an entry at the head without applying it; None means allowed."""
        return self.rules.check(self.state, self._entry(author, op, chain, fields))

    def add(self, author: str, op: str, **fields) -> ScriptEntry:
        """Append an entry; the rules must allow it."""
        entry = self._entry(author, op, None, fields)
        problem = self.rules.check(self.state, entry)
        assert problem is None, f"{op} by {author[:2]} refused: {problem}"
        self.state = self.rules.apply(self.state, entry)
        self.entries.append(entry)
        return entry

    def join(self, key: str) -> str:
        """`key` requests with the standing code and the owner overrides; returns the request."""
        request = self.add(key, "join_request", via=self.code)
        self.add(OWNER, "override", request=request.hash)
        return request.hash

    @classmethod
    def standard(cls) -> "Script":
        """OWNER creates a secure room; M1 and M2 join and are promoted in that order; A, B join."""
        script = cls()
        script.add(OWNER, "create", name="Room", mode="secure", endpoint=NODE,
                   recovery_key=recovery_key(RECOVERY))  # fmt: skip
        script.code = script.add(OWNER, "code_create").hash
        for manager in (M1, M2):
            script.join(manager)
            script.add(OWNER, "promote", member=manager)
        for member in (A, B):
            script.join(member)
        return script
