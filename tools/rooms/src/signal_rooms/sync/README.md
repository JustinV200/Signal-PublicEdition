# signal_rooms.sync

Keeps every room's log and content items in step with the other members over the msg ALPN. The
daemon's `sync` worker (`daemon/workers/sync.py`) runs one inbox loop and one ticker thread.

## Public API (`from signal_rooms.sync import ...`)

- `SyncEngine(identity, state_dir, link, pairing)`, the `"sync"` component:
  `handle_msg(item) -> bytes`, `register(frame_type, Registration)` (typing, presence, chunk,
  rebuild_wip: later units add their own handlers; `ValueError` on a duplicate or a non-wire
  type), `register_rpc(method, handler, min_mode=None)` (add an `rpc` method; the engine owns the
  `rpc` frame type through `RpcRouter`), `appended(room_id)` (notify every target of a new log entry), `posted(room_id)` (notify
  the members of a new item), `append_entry(room_id, record) -> hash` (for log
  entries made here; `ValueError` in words if refused), `sync_now(room_id=None) -> int`,
  `pull(room_id, node) -> PullReport`, `status()`, `has(room_id, hashes)`, `targets(room)`, `content`.
- `RoomContentApi`, the `"room_content"` component (U22's `RoomContent` protocol): `can_post`,
  `post` (signs, stores, then notifies the members), `accepted`.
- `admission_of(engine, room_id) -> str | None`: names our current membership (room settings and the folder sync record are tied to it); it changes on a rejoin or reinstate, once a leave of ours is stored, even a voided one, and once a kick of ours is placed. Refused kicks don't count, since the log keeps those too.
- `let_in_by(room)` (the join request that let us in, or the create, reinstate or rotate entry) and `own_entries(room, ops)` (our stored entries with those ops); the caller holds `room.lock`.
- `InboxLoop(link, engine, pairing)`: `via == "pair"` items go to `pairing.handle`, the rest to
  the engine. It never sends, so it can't block on a peer.
- `OpenRoom` (one room's log, items, view, peers; from `sync.rooms`), `PeerKind`, `Peer`, `PeerGuard`,
  `Registration`, `Sender`.
- `ROOM_NOT_READY`: the words every read uses for a room that isn't open here.

## Files

`peers.py` (kinds and admission), `drops.py` (the drop table), `guard.py`, `content_api.py`,
`engine.py`, `ticker.py`, `inbox.py`; `rooms/` has the open rooms, the entry gate and what to ask
for, and `protocol/` the frames (see their READMEs).

## Decisions

- **Storage:** log entries at `<room folder>/log/<hash>.json`, items at `log/items/<hash>.json`
  (spec 9; the files scanner skips `log/`).
- **Peer kinds** come from the log and the pairing host only, never from a frame: MEMBER (bound
  device of a member), PENDING (a pending join request's device; at most 16 per room, approved
  requests first, then lowest request hash, so strangers' joins can't multiply peers), KICKED (the kicked key's device
  just before the kick), PAIRED (joiner who confirmed a code for the room in the last hour,
  `PairHost.paired()`), NONE.
- **Admission = MEMBER + PENDING + KICKED + PAIRED nodes** minus ourselves and blocked peers.
  With no rooms and nobody paired nothing is admitted or changed (M3 behaviour); once there is a
  room, `hello_open` goes off (A16). Re-applied every 30 s, since a restarted sidecar forgets it.
- **Join seams:** `engine.pull_soon(room, node)` queues a pull from one peer and
  `engine.last_pull_ok(room, node)` says when the last one worked (the joiner's "have I seen the
  log" test). `OpenRoom.index_status` mirrors `rooms.json`; `RoomContentApi.can_post`/`post` need
  `"member"`, so a room still being joined posts nothing (receiving is unchanged, D8).
- **Notify never blocks the inbox:** handlers answer from local stores. A `notify` or `heads` that
  shows something we lack only queues a pull; all sends run on the ticker thread.
- **Schedule:** index reload 5 s; link-up check 5 s (a new link queues a pull); a pull from every
  member every 30 s and at start; a send that fails marks the peer offline (30 s, doubling to
  5 min) until then or until it reaches us. A peer that ran a send out to its timeout or a pull
  past its deadline backs off the same way, but only a member's link coming up (or a later pull
  that answers in time) clears that, not its own frames. Each send's timeout is cut to the time
  left before the pull's deadline. Pending, kicked and paired peers are pulled only when
  prompted, at most once per 30 s from the end of the last pull, and a pull from one has a 15 s
  deadline. They get notifies for log entries over a live link only, never items. No gossip: a third member's cycle
  carries news on.
- **Entry gate (rooms/entry_gate.py, rooms/trial.py):** a peer's log entries are stored only if
  asked for (or ancestors of that; a reply missing an asked entry we lack counts as cut, so its
  connected entries count) and placed on a held parent. A join not bound by a good pass to a
  code or invite it builds on (or an invite_accept not by the invitee) is bad
  (rooms/join_binding.py; a named entry it doesn't build on is left to the trial, so every
  replica judges alike). Then a trial replay (the real order and rules over the held entries
  plus the reply's, in memory) learns the anchored keys: owner,
  manager or member in any trial state, and recovery keys committed in placed entries. Every
  entry by an anchored key is stored, placed or not, with its reply ancestors, so all
  members converge (spec 7.7 "Forks"); replay decides validity. A never-seen key's join is
  kept if an anchored entry builds on it or the trial places it on a held or kept entry (8
  unvouched per reply), and skipped without an offense otherwise; its other entries are skipped
  too if a join, a rotate's `new_key` or a recovery commit ties it to the room, or they sit in a
  cut reply or under a departed key's entry dropped for its cap, and bad if not. Known limit: a
  key that isn't a member now keeps at most 4096 held entries that are unplaced or joins,
  counting never-seen keys' entries it carried in; past that they are skipped unless a placed
  entry other than a join builds on them. The puller also asks for log heads that waiting items of members and cut-off
  keys name. Skipped hashes aren't asked for again in the same pull.
- **Drop policy (D126), receiver and sender, one table:** chat and receipt_batch always; agent and
  compact from read_only_agent; intent from secure; file_version and share at full_trust. Below
  that a peer gets (and keeps) a stub, the signed record alone, so chains stay whole. The
  requester's mode is its effective mode, so a member who hasn't opted in gets nothing above its
  own level. After an opt-in the fields are fetched by hash on the next pull (`missing_fields`),
  asked per peer once per 10 minutes.
- **Ended and kicked rooms** still swap log entries, never content.
- **Throttle (guard.py):** 20 requests/s with a burst of 60; going over, or any refused frame,
  is an offense; 10 offenses in 60 s throttle the peer for 60 s (everything refused unparsed); a
  third throttle within an hour blocks it for a day by identity key (members and kicked keys;
  pending and paired peers by node, since a live-code holder can mint keys (a pass binds a
  request to its node), and a node that just paired wins over a request naming it). Blocks are in memory only.
- **Test switches:** `SIGNAL_ROOMS_SYNC_OFF=1` makes the worker not start (proof scripts that read
  the sidecar inbox themselves). `/sync/test/post` needs the console token and test signing.

## Depends on

`wire`, `content`, `log` and `log.recovery` (`ROOM_RULES`), `pairing` (duck-typed `handle` and
`paired`), `sidecar`, `store`, `identity`, `signing`.
