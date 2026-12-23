# identity

The install's two Ed25519 keys, its fingerprint and its profile.

- `keys.py`: `create_identity`, `load_identity`, `public_keys`, `has_identity`, `moving_words` (why none may be made mid-move), `LoadedIdentity`
  (the identity key in memory, the endpoint seed decrypted only on `endpoint_seed()`). Seeds are
  sealed with `signal_rooms.secrets`, each with its own entropy.
- `fingerprint.py`: `fingerprint(public_key)`, the 8x4 base32 name people compare out loud.
- `profile.py`: `Profile`, `validate_name` (no control or bidi characters), `load_profile`,
  `save_profile`, `wire_profile` (the part of the hello that carries names).
- `moving.py`: `send_identity`, `receive_identity`, `activate_identity`, `drop_arriving`, the
  steps `fleet migrate` runs (`rooms identity send|receive|activate|drop`) to move the keys, the
  recovery codes and the relay key to another PC, sealed again there.

Depends on `signal_rooms.secrets`, `signal_rooms.owner_only`, and inside `moving.py`'s functions on
`membership.recovery_file` and `member_relay`. Errors: `IdentityError`,
`ProfileError`, and `SecretStoreError` passes through.
