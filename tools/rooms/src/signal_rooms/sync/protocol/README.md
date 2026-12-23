# signal_rooms.sync.protocol

The frames sync swaps, on the serve side, the pull side and in the receiver's policy.

## Public API

- `Server(rooms, guard, registry, paired).handle(item) -> bytes`: rate check, then
  `wire.parse_request` with our policy (sender kind and registration, before the body is decoded),
  then the handler under the room's lock. A refused or malformed frame counts an offense. A
  handler's `ValueError` is an error reply; a reply over the frame cap becomes "reply too big".
- `Registration(handler, kinds={MEMBER}, content=True, min_mode=None)` and
  `refusal(registration, sender)`, in this order: unregistered, unknown room, sender kind not
  allowed, content in a room that ended or where we aren't a member, either side's mode below
  `min_mode`. `Sender(node, key, kind, room, room_id)`.
- `sync_registrations(on_behind)`: the four sync frames. `heads`, `notify`, `want_entries`:
  members, pending, paired and kicked peers (log only). `want_items`: members only, content.
- `RpcRouter().add(method, handler, min_mode=None)`: owns the `rpc` frame type (members only,
  content); an unknown method or a mode below `min_mode` is an error reply. Used through
  `SyncEngine.register_rpc`.
- `Puller(guard, link).pull(room, peer) -> PullReport(ok, entries, items, bad, error)`.
- `pack(values, max_count, budget)`: fit records under the frame cap (256 records, 960 KiB).

## Frame bodies (exact keys; see `wire/types.py`)

- `heads` request and reply `{log: [tips], items: [{author, aseq, hash}]}`; the reply's `items` is
  empty unless both sides are members of a live room.
- `want_entries {hashes, have}`: the wanted entries and their ancestors the asker lacks (`have`
  is the asker's tips), oldest first, up to 256 per reply and 960 KiB, so a long log comes in a few rounds. Only the
  entries that fit are turned into JSON.
- `want_items {after: [{author, aseq}], hashes, limit}`: per-author catch-up and fetch by hash.
  Bundles the requester's mode can't hold are sent as stubs.
- `notify {log, items}`: reply `{}`.

## Pull

`heads`, then log rounds (at most 64) until nothing new, then item rounds (at most 32) if we and
the peer are members of a live room. Bad records or a malformed reply count an offense and end
the pull; an error reply doesn't (our view may be stale); a dead link is "unreachable"; a send
that ran out its timeout, or a pull past its deadline (60 s, 15 s for a non-member), is "took
too long"; each send's timeout is cut to the time left before that deadline. Entries the gate
skipped (see `sync/rooms`) aren't asked for again in the same pull.
