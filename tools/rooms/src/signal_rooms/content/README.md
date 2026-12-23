# signal_rooms.content

Signed content items (spec 7.7 "Signed content"): every chat line, agent entry, file version,
compact, intent, receipt batch and share is a signed record of kind `room_item`, chained per
author. A receiver accepts one only if the replayed log allows it.

## Public API (`from signal_rooms.content import ...`)
- `sign_item(key, ItemHeader, type, fields)`, `verify_item(record)`, `make_item_body`,
  `validate_item`, `content_hash`, `item_bundle`, `open_bundle`, `ItemError`. Signed body:
  `{room, head, aseq, aprev, type, ts, endpoint, content}`. `head` is the log head the author
  had; `endpoint` the signing device's node id (it must be the bound one); `content` the sha256
  of the canonical type fields. The fields travel beside the record in a bundle
  `{record, fields?}` and aren't signed directly; a bundle without `fields` is a stub that
  verifies, stores and forwards without any content. Each type's owner unit validates its own
  fields.
- `LogView.from_store(log_store, rules)`: the replayed log (current state, state at a head, the
  cut-off that ended an admission). Rebuild it when the log changes.
- `ContentStore(items_dir, room_id)`: `load`, `add(bundle)`, `get`, `fields(hash)`,
  `after(author, aseq, limit)` (bundles, for `want_items`; stubs stay stubs), `heads()` (for `heads` / `notify`). One `<hash>.json` per item.
  A second valid signature over a held item is a duplicate, not a fork: the first one stays.
- `RoomItems(store)`: `receive(bundle, view) -> Received(verdict, newly_accepted, newly_not_accepted)`, `recheck(view) -> (newly accepted,
  newly not accepted)`, `accepted()`, `post(key, view, type, fields, endpoint, ts)`,
  `kick_cutoff(view, author) -> (last_aseq, last_item)` for kick, leave and rotate entries.
  `missing_fields()` lists accepted or waiting items we hold only as stubs: U13a re-fetches
  those by hash from other peers, and again on a mode or opt-in change. A refused item we
  already held keeps its content (a later log entry may accept it again); `served(bundle, hash)`
  gives peers a stub.
  Call `recheck` after `load()` and whenever the log changes: U22 rolls file versions back from
  the second set, U13a re-fetches after a voiding rotate from the first.
- `TYPE_MIN_MODE`: the lowest mode that allows each item type (sync's drop policy reads it).
- `Verdict(status, reason)`: `ACCEPT`, `REJECT` or `PENDING`.

## Decisions
- `aseq` never repeats per author per room. A re-admission restarts the chain (`aprev` None) but
  numbering continues above the last cut-off's `last_aseq`.
- Kicked, left and rotated-out keys are cut off the same way: only items on the chain ending at
  the entry's `last_item` count. (Departed members' `leave` entry carries the cut-off too.)
- A receiver keeps every signature-valid item, so which items are kept and their verdicts don't
  depend on arrival order. Whether an item holds its content or is a stub can depend on order;
  `missing_fields()` heals that. A new item's fields are kept only if it is accepted, or waiting
  with an author who is a member; a first post is judged by the state right after its author's
  admission. Waiting and plainly refused items are capped at `MAX_PENDING_PER_AUTHOR` per
  author; gate stubs and poisoned items are bounded by the chain itself.
- Caps: `MAX_PENDING_PER_AUTHOR` (64) waiting or refused items per author, and
  `MAX_HELD_STRANGERS` (256) room-wide for authors who aren't members now (members, even with
  an unsynced head, only face the per-author cap, so a flood can't stall a member's chain). A new waiting item from a non-member is kept as a
  stub (re-fetch via `missing_fields()`).
- An item that fails the member or device check at its own head is `unfit`: not kept on receive
  and deleted by `recheck`. It is never a fork partner or chain link, so a stray item can't
  poison an honest chain, and storage depends only on the final log. `recheck` also trims each
  (author, aseq) slot to two items, ranked by status (accepted, which includes a kick's
  recorded chain, then waiting, then poisoned or gate-refused, then refused) and then lowest
  hash.
- A gate refusal (type or mode) never breaks the author's chain: later items chain after the
  stub. Only a poisoned chain (equivocation, or chained after it) carries on to later items.
  `accepted()` lists accepted items whose content we hold.
- `missing_links()` lists the `aprev` hashes that waiting items name but we don't hold; U13a
  fetches them by hash from other peers (it covers a new joiner whose join hasn't synced).

Lowering the room mode hides content; it doesn't erase it from members' disks.

## Verdict order (first failure wins)
1 room; 2 log head known (else pending); 3 member at the head; 4 bound endpoint; 5 past
admission: must sit on the recorded chain (then skip to 7); 6 equivocation (two items, same
author and aseq, same admission: both `poisoned`), then the link to the previous item (a
poisoned predecessor poisons it, a gate-refused one doesn't); 7 type allowed at the carried
head and at the current head (else a `gate` refusal). Steps 1-6 are chain soundness.

## Layout
`item.py` (body), `rules.py` (type gates), `log_view.py`, `chains.py` (index), `judge.py`,
`store.py`, `room_items.py` (receiver side), `ledger.py` (verdicts, caps, purge), `posting.py`
(post, kick cut-off).

## Depends on
`signing`, `checks`, `owner_only`, and `log` (store, order, rules). Not on `log.recovery`.
