# signing

One signed-record shape for everything rooms signs (log entries, content items, later pairing payloads).

## Wire shape

`{"alg":"ed25519","v":1,"kind":<str>,"author":<64 lowercase hex Ed25519 public key>,"body":<object>,"sig":<canonical base64, 64 bytes>}`

- **Signed bytes:** `b"signal-rooms <kind> v1\x00"` + canonical body. The kind in the domain line stops a record of one kind being replayed as another.
- **Canonical:** `json.dumps(sort_keys=True, separators=(",", ":"), ensure_ascii=False)` as UTF-8. Floats, tuples, bytes, non-text keys, ints beyond +-(2**53-1) and nesting past 32 levels are refused.
- **Hash:** sha256 (lowercase hex) of the canonical record **without `sig`**: one body, one record. Ed25519 lets a key sign a body in many valid ways, and all of them have the same hash. Stores keep the copy they held first and never swap it; installs may hold different signatures for one hash, and nothing compares them. The hash proves nothing about the signature, so `verify_record` checks every received copy (and refuses non-canonical base64), also when its hash is already held.
- **Keys:** an author key of small order (one signature would fit any body), a non-canonical one or bytes off the curve are refused (`checks.public_key_problem`).
- **Cap:** 64 KiB of canonical record bytes, checked before any signature work. Unknown alg or v is refused in words.

## Public API (`from signal_rooms.signing import ...`)

`sign_record(key, kind, body) -> SignedRecord`, `verify_record(record, kind) -> SignedRecord` (use `functools.partial(verify_record, kind="room_log")`), `SignedRecord` (`hash`, `author`, `kind`, `body`, `to_json()`), `canonical_bytes`, `signing_bytes`, `record_hash`, `RecordError`, constants `RECORD_ALG`, `RECORD_VERSION`, `MAX_RECORD_BYTES`.

Who may call `sign_record` is the daemon's console-token rule, not this package's.

## Depends on

`cryptography` (Ed25519) and `signal_rooms.checks`.
