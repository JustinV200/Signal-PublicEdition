# relays

The relay list (`relays.json`): mode `public`, `custom` or `public_then_custom`, and up to 8 https
urls. `validate_relays` applies the same rules as the sidecar's `/v1/start`; `load_relays` returns
the public default when the file is missing; `check_relay_url` also checks a hello's relay hint.

iroh can't order "public, then custom" (it picks the home relay by latency), so the sidecar uses
both together. Depends on `signal_rooms.owner_only` only.
