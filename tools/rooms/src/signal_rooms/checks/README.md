# checks

Shared value and field validators for rooms wire frames, log entries and records, so nobody writes hex, int or base64 checks twice.

## Public API (`from signal_rooms.checks import ...`)

- Primitives: `is_hex`, `is_int` (never a bool), `has_control_chars` (Cc/Cf, so names in log entries refuse both joiners, unlike chat text: look-alike names are the bigger risk, and allowing them later would make older installs refuse the whole entry), `decode_b64` (canonical only), `CheckError`, `MAX_SAFE_INT`.
- Field factories, each returning a `Check` (value -> `None` or the problem in words): `hex_field`, `int_field`, `bool_field`, `text_field`, `one_of`, `nullable`, `list_field`, `b64_field`, `any_object`, `object_field`.
- Ed25519 public keys: `public_key_problem(bytes)` and the `key_field` factory refuse keys of small order (`SMALL_ORDER_KEYS`), non-canonical ones and bytes that aren't a curve point.
- `check_object(value, required, optional=None, what="body")` returns the dict or raises `CheckError("<what>: <field>: <problem>")`.

## Depends on

Python standard library only.
