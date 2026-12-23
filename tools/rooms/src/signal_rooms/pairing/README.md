# pairing

Join codes and the PAKE pairing between a joiner and a room's host, over the sidecar's rendezvous
endpoints (iroh only). A joiner who types `PPPPP-SSSSSS` learns the room id, the create entry,
the code entry hash and the host's real node id and identity key. Signing the `code_create`
entry, votes and joining the log stay in U13b.

## Public API (`signal_rooms.pairing`)

- `new_code() -> JoinCode`, `parse_code(text) -> JoinCode` (`PairingError("format")`),
  `public_hash(public) -> str` (the `code_create.code` value), `EXPIRY_PRESETS_S = (900, 3600,
  86400)`, `DEFAULT_EXPIRY_S`.
- `PairHost(link, clock=time.time)`: `open_code(code, offer, expires_at) -> rendezvous node id`,
  `close_code(public) -> bool` (revoke), `sweep() -> expired publics`, `codes() -> list[dict]`,
  `handle(item) -> reply bytes` (never raises), `paired() -> {joiner node: room id}` (joiners
  who confirmed a code in the last hour; sync serves them the log until their join request),
  `add_paired(node, room, ttl_s=3600)` (count a node as paired without a code, e.g. an invitee
  just given a pass, or a joiner's inviter). `open_code` also takes the code's `pass_key`
  (an `Ed25519PrivateKey`, the private half of the `code_create` entry's `pass_key`).
- `join_with_code(link, Joiner(node_id, identity), code_text, JoinOptions()) -> Paired`
  (`Paired(offer, join_pass)`, `JoinPass(ts, sig)`); `verify_create(room, create)`.
- `Offer(room, create, code_entry, inviter_node, inviter_identity)`.
- `PairingError(reason, words)`, `reason` in `format | unreachable | wrong_code | refused |
  bad_payload`.

## How it works

The rendezvous key is HKDF of the code's public part only, so the secret part never appears in
anything a recorder could test offline. The joiner (SPAKE2_A) and host (SPAKE2_B) run SPAKE2 on
the whole code; HKDF then splits the key into two confirm tags and a seal key, bound to the
rendezvous id, the joiner's link-authenticated node id and the session id. The host's offer is
sealed with AES-256-GCM; the joiner checks that the create entry is a signed log `create` whose
record hash is the room id.

## Frames (ALPN pair; every frame at most 32 KiB, size checked before decoding)

- Request `{"v":1,"t":"pake1","b":{"sid":<32 hex>,"msg":<b64, 33 bytes>}}` -> ok
  `{"v":1,"ok":true,"b":{"msg":<b64 33>,"confirm":<b64 32>}}`.
- Request `{"v":1,"t":"pake2","b":{"sid","confirm":<b64 32>,"joiner":<64 hex identity key>}}` -> ok
  `{"v":1,"ok":true,"b":{"nonce":<b64 12>,"sealed":<b64>}}`.
- Error: `wire.encode_error(words)`. Exact keys only; unknown `t` refused.

## The join pass

On a good confirm the host signs a pass (`log/rules/join_pass.py`) with the code's pass key over
(room, code entry, `joiner`, the link-authenticated joiner node, host clock now) and seals it
with the offer (`pass: {ts, sig}`). The joiner's `join_request` must carry it and use that ts.
A replayed pake2 returns the same sealed pass. The pass key is memory-only, so a code doesn't
survive a daemon restart.

## The attempt rule

`failed` counts sessions that ended unconfirmed (a bad confirm, or no pake2 within 60 s);
`pending` counts live ones. A new `pake1` is answered "busy, try again" (not counted) while
`failed + pending >= 3`, and the code closes the moment `failed` reaches 3. Each `pake1` reply
hands out a confirm tag that tests exactly one password guess, so this caps guesses at 3 per
code, even with concurrent attackers. A joiner whose guess is wrong stops after the first reply,
so the host sees that guess end when its session times out. A repeated `pake1` or `pake2` for
the same (joiner node, session) gets the cached reply and counts nothing (the sidecar may
deliver a frame twice).

## Why `spake2==0.9`

Pure Python, MIT, depends only on `cryptography`; the library says it isn't constant-time. That
is fine here: an attacker gets at most 3 sessions per code, over the network, against a 30-bit
secret that dies within 24 h. The RustCrypto crate would need sidecar routes holding PAKE state
and a Cargo.lock change, against the rule that the sidecar carries opaque frames.

## Daemon seam

`daemon/workers/pairing.py` publishes `context.component("pairing")` (a `PairHost`) and sweeps
every 5 s. It does not poll the inbox: U13a's inbox loop must pass items with `via == "pair"` to
`context.component("pairing").handle(item)` and reply with the result. U13b's routes call
`open_code` / `close_code`.

## Limits

An offer is at most 23 KiB (so the sealed reply fits one 32 KiB frame once base64 is added);
`open_code` refuses larger. At most 16 codes open per host (the sidecar's cap); a code lives at
most 24 h.

## Depends on

`signal_rooms.checks`, `signal_rooms.wire` (strict JSON, `encode_error`), `signal_rooms.signing`,
`signal_rooms.log` (create entry validation), `signal_rooms.sidecar` (`PairLink`, frame cap),
and `spake2`, `cryptography`.
