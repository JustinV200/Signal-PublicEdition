"""A small room builder for recovery tests: real recovery keys, stub-signed identity entries.

`RecoveryRoom` wraps a DagBuilder and replays through the wired `ROOM_RULES`, so a test runs the
real signature, parent and spent-code checks.
"""

from collections.abc import Callable
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fakes.fake_rules import DagBuilder
from fakes.join_pass import PASS_PUB, pass_sig
from fakes.rules_script import NODE, OWNER, defaults

from signal_rooms.log.order import ReplayResult, replay
from signal_rooms.log.recovery import (
    ROOM_RULES,
    derive_recovery_key,
    new_recovery,
    recovery_commit,
    sign_recovery,
)


def fresh_key() -> Ed25519PrivateKey:
    """A new random recovery key."""
    return derive_recovery_key(new_recovery().code)


def public_hex(key: Ed25519PrivateKey) -> str:
    """The key's public half as the log writes it."""
    return recovery_commit(key)["public_key"]


class RecoveryRoom:
    """A room whose owner committed recovery key `k0` at create."""

    def __init__(self) -> None:
        self.b = DagBuilder()
        self.k0 = fresh_key()
        self.root = ""
        self.code = ""

    def create(self) -> str:
        """OWNER creates a secure room committing `k0` and a standing join code; returns it."""
        self.root = self.b.add(
            OWNER, "create", None, recovery_key=recovery_commit(self.k0), name="Room",
            mode="secure", endpoint=NODE,
        )  # fmt: skip
        self.code = self.b.add(
            OWNER, "code_create", self.root, **defaults("code_create", 1) | {"pass_key": PASS_PUB}
        )
        return self.code

    def request(self, member: str, head: str) -> str:
        """`member`'s join_request under `head` with a real pass for the standing code."""
        fields = defaults("join_request", 1)
        # DagBuilder entries all carry ts 1 and the builder's room (None until `create()` is used).
        sig = pass_sig(self.b._room, self.code, member, fields["endpoint"], 1)  # noqa: SLF001
        return self.b.add(member, "join_request", head, via=self.code, **fields | {"pass_sig": sig})

    def join(self, member: str, head: str) -> str:
        """`member` joins with the code and the owner overrides; returns the new head."""
        request = self.request(member, head)
        return self.b.add(OWNER, "override", request, request=request)

    def rotate(
        self, parent: str, key: Ed25519PrivateKey, new_key: str, next_key: Ed25519PrivateKey
    ) -> str:
        """A rotate signed by `key` (its public hex is the author) committing `next_key`."""
        fields = defaults("rotate_owner_key", 1) | {"recovery_key": recovery_commit(next_key)}
        return self.b.add(public_hex(key), "rotate_owner_key", parent, new_key=new_key, **fields)

    def signed(
        self,
        author: str,
        op: str,
        parent: str,
        key: Ed25519PrivateKey,
        sign: Callable[[dict], dict] | None = None,
        **fields: Any,
    ) -> str:
        """A hand-over entry (transfer, step_down, leave) with a recovery signature by `key`.

        `sign` replaces the default signer to build a bad signature.
        """
        sign = sign or (lambda body: sign_recovery(key, author, body))
        return self.b.add_signed(author, op, parent, sign, **defaults(op, 1) | fields)

    def transfer(self, parent: str, to: str, key: Ed25519PrivateKey, **fields: Any) -> str:
        """OWNER's transfer to `to`, signed by `key`."""
        return self.signed(OWNER, "transfer", parent, key, to=to, **fields)

    def replay(self) -> ReplayResult:
        """Replay everything built so far through the wired rules."""
        return replay(self.b.verified(), ROOM_RULES)
