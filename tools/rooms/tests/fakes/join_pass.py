"""A fixed pass key for tests, and a helper that signs real join passes with it.

The key is public test data (its bytes are 0..31); never use it outside tests. No pytest import.
"""

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from signal_rooms.log.rules import PassClaim, sign_pass

PASS_KEY = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
PASS_PUB = (
    PASS_KEY.public_key()
    .public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    .hex()
)


def pass_sig(room: str, ref: str, joiner: str, endpoint: str, ts: int) -> str:
    """The pass signature PASS_KEY gives for this claim."""
    return sign_pass(PASS_KEY, PassClaim(room, ref, joiner, endpoint, ts))
