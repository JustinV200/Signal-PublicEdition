"""Recovery signatures: the current recovery key's proof on a transfer, step-down or leave.

Part of log/recovery. The signature covers the whole entry body (minus the signature itself) and
the entry author, so it can't be moved onto another entry or replayed by another signer.
"""

import base64
from collections.abc import Mapping
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from signal_rooms.checks import CheckError, decode_b64
from signal_rooms.log.recovery.code import recovery_commit
from signal_rooms.log.rules import EntryView, RoomState
from signal_rooms.signing import signing_bytes

RECOVERY_KIND = "room_recovery"


def recovery_message(author: str, body: Mapping[str, Any]) -> bytes:
    """The bytes a recovery signature covers: the signer-less entry body and its author."""
    entry = {k: v for k, v in body.items() if k != "recovery_sig"}
    return signing_bytes(RECOVERY_KIND, {"author": author, "entry": entry})


def sign_recovery(key: Ed25519PrivateKey, author: str, body: Mapping[str, Any]) -> dict:
    """The `recovery_sig` field for an entry by `author` with this `body`."""
    sig = base64.b64encode(key.sign(recovery_message(author, body))).decode()
    return recovery_commit(key) | {"sig": sig}


def sig_verifies(entry: EntryView, public_key: str) -> bool:
    """Whether the entry's `recovery_sig` is a valid signature by `public_key` on this entry."""
    sig = entry.body.get("recovery_sig") or {}
    try:
        public = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key))
        public.verify(decode_b64(sig.get("sig")), recovery_message(entry.author, entry.body))
    except (InvalidSignature, CheckError, ValueError):
        return False
    return True


def recovery_sig_problem(state: RoomState, entry: EntryView) -> str | None:
    """Why the entry's recovery signature isn't good under `state`, or None when it is."""
    current = state.recovery_key
    if current is None:
        return "no recovery key is committed"
    sig = entry.body.get("recovery_sig")
    if not sig:
        return "needs the recovery signature"
    if any(sig.get(f) != current[f] for f in ("public_key", "alg", "v")):
        return "not signed by the current recovery key"
    return None if sig_verifies(entry, current["public_key"]) else "bad recovery signature"
