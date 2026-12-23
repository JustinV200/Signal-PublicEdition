# signal_rooms.sync.rooms

The install's open rooms for sync: each room's log, items, replayed view and peers, the gate on
log entries peers send, and what we still want from a peer.

## Public API (`from signal_rooms.sync.rooms import ...`)

- `OpenRoom(entry, own_key)`: `load()`, `refresh()`, `add_entries(records, asked) -> Vetted`
  (`records` stored, `bad`, `skipped`), `append(record)`, `receive_items(bundles) ->
  ItemsResult`, `own_status()`, `mode_of(key)`, `own_mode()`, `ended`, `content_open()`, `tips()`,
  `item_heads()`, `own_item_head()`, `summary()`. Every method takes the room's lock.
- `RoomSet(state_dir, own_key)`: `reload()`, `get(room_id)`, `all()`,
  `folder_missing(room_id)`; every room in `rooms.json`, whatever its status, whose folder is
  there. One missing its folder at the first try stays closed until the daemon restarts, even if
  the folder comes back (it could be half copied). `FOLDER_MISSING` is what chat, `/skills/list`,
  admin actions and a rejoin then say.
- `wanted_entries(room, their_tips, skip=())` (also the log heads waiting member items name),
  `after_rows`, `fetch_hashes`, `is_behind`, `has`.
- `is_caught_up(room, theirs, skipped)`: whether we hold all a member's `heads` reply showed,
  our own last item by hash (the same number can be another item).
  `OpenRoom.is_held()` says whether a restore still stops us signing here (`store/restore_hold.py`)
  and `held_words()` why. A room we aren't a member of isn't held, so we can ask to join again.
- `Vetted(records, bad, skipped)`.
- `clear_marks(room)`, `room_segments(room) -> (marks, Segments)`, `ClearMark` (`clears.py`): the
  room's Clears, and which stretch between them an item belongs to, by its signed `head`.

## Files

`room.py` (OpenRoom), `room_set.py` (RoomSet), `entry_gate.py` (vet a peer's log entries before
they are stored: structure checks, then `trial.py` keeps anchored keys' entries, found by a trial
replay; see their headers and sync/README.md "Entry gate"), `reply_tree.py` (parent walks inside
a reply), `item_heads.py` (log heads our waiting items lack, for the puller), `wants.py` (what to
ask for).

## Depends on

`content`, `log`, `log.order` (`replay`, the gate's trial), `log.recovery` (`ROOM_RULES`),
`log.rules`, `signing`, `store`, and
`sync.drops` and `sync.peers`.
