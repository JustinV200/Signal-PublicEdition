"""signal_rooms.signing: signed records (sign, verify, hash)."""

from signal_rooms.signing.canonical import RecordError, canonical_bytes
from signal_rooms.signing.record import (
    MAX_RECORD_BYTES,
    RECORD_ALG,
    RECORD_VERSION,
    SignedRecord,
    record_hash,
    sign_record,
    signing_bytes,
)
from signal_rooms.signing.verify import verify_record

__all__ = [
    "MAX_RECORD_BYTES",
    "RECORD_ALG",
    "RECORD_VERSION",
    "RecordError",
    "SignedRecord",
    "canonical_bytes",
    "record_hash",
    "sign_record",
    "signing_bytes",
    "verify_record",
]
