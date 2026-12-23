"""Check a received record and return it as a SignedRecord.

Part of signing/. Use from a daemon as functools.partial(verify_record, kind="room_log").
"""

import copy
import re

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from signal_rooms.checks import CheckError, decode_b64, is_hex, is_int, public_key_problem
from signal_rooms.signing.canonical import RecordError, canonical_bytes
from signal_rooms.signing.record import (
    KIND_PATTERN,
    MAX_RECORD_BYTES,
    RECORD_ALG,
    RECORD_FIELDS,
    RECORD_VERSION,
    SIGNATURE_BYTES,
    SignedRecord,
    record_hash,
    signing_bytes,
)


def _check_shape(record: object, kind: str) -> dict:
    """Steps 1-4: fields, alg/version, kind, author and body types. Returns the record dict."""
    if not isinstance(record, dict) or set(record) != RECORD_FIELDS:
        raise RecordError("record has the wrong fields")
    if record["alg"] != RECORD_ALG or not is_int(record["v"], RECORD_VERSION, RECORD_VERSION):
        raise RecordError("unsupported record alg/version")
    got = record["kind"]
    if not isinstance(got, str) or not re.fullmatch(KIND_PATTERN, got):
        raise RecordError("record kind is malformed")
    if got != kind:
        raise RecordError(f"record is a {got}, expected {kind}")
    if not is_hex(record["author"]):
        raise RecordError("record author must be 64 lowercase hex characters")
    if not isinstance(record["body"], dict):
        raise RecordError("record body must be an object")
    return record


def verify_record(record: object, kind: str) -> SignedRecord:
    """Verify `record` is a correctly signed record of `kind`.

    Returns:
        The SignedRecord with its hash.

    Raises:
        RecordError: wrong shape, alg/version, kind, oversize, bad signature, in words.
    """
    checked = _check_shape(record, kind)
    if len(canonical_bytes(checked)) > MAX_RECORD_BYTES:
        raise RecordError(f"record is over {MAX_RECORD_BYTES} bytes")
    try:
        sig = decode_b64(checked["sig"])
    except CheckError as error:
        raise RecordError(f"record sig {error}") from error
    if len(sig) != SIGNATURE_BYTES:
        raise RecordError(f"record sig must be {SIGNATURE_BYTES} bytes")
    # The library loads any 32 bytes, and a weak key would let anyone sign as this author.
    author = bytes.fromhex(checked["author"])
    problem = public_key_problem(author)
    if problem:
        raise RecordError(f"record author {problem}")
    public = Ed25519PublicKey.from_public_bytes(author)
    try:
        public.verify(sig, signing_bytes(kind, checked["body"]))
    except InvalidSignature as error:
        raise RecordError("bad signature") from error
    return SignedRecord(**copy.deepcopy(checked), hash=record_hash(checked))
