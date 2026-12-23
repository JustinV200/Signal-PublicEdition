# wire

The one strict parser for frames members swap over the msg link (ALPN `signal/rooms/msg/0`). The sidecar carries frames as opaque bytes; this package is where they become Python values.

## Envelope

- Request: `{"v":1,"room":<64 hex|null>,"t":<type>,"b":{...}}`
- Reply: `{"v":1,"ok":true,"b":{...}}` or `{"v":1,"ok":false,"error":"<words>"}`
- At most 1 MiB. Exact keys only; floats, NaN and duplicate keys are refused.

## Order on every inbound request

1. Size check (before any decoding).
2. Strict JSON decode of the envelope.
3. The receiver's policy on `(type, room)`. A refusal raises `FrameRefused`; the body is never looked at.
4. The body schema for that type.

## Public API

`parse_request(raw, policy)`, `encode_request`, `parse_reply(raw, frame_type)`, `encode_reply`, `encode_error`, `loads_strict`, `JsonError`, `MAX_FRAME_BYTES`, `WIRE_VERSION`, `FRAME_TYPES`, `FrameError`, `FrameRefused`, `Request`, `Reply`, `FramePolicy`.

The type table (room or not, request and reply fields) is in [`types.py`](types.py).

## Sync bodies

- `want_entries` asks `{hashes, have}`: `have` is the asker's log tips, so the server sends the
  wanted entries plus their ancestors the asker lacks.
- `want_items` asks `{after, hashes, limit}`: `after` is per-author catch-up, `hashes` fetches by
  item hash. Both lists may be empty (an empty request gets an empty reply).

- `rebuild_wip` asks `{repo, have}`: the linked repo's id and the receiver's remote-main commit.

## Notes

- The policy is the caller's: mode, membership and opt-in at the current log head live in the sync engine. This package only fixes its signature.
- Records inside frames are only shape-checked here; the feature verifies them with `signing.verify_record`.
- Depends on `signal_rooms.checks`.
