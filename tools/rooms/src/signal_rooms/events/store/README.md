# events/store

The feed's sqlite database `<state dir>/events.db`: owner-only, WAL, moved aside to
`events.db.bad-<time>` when unreadable or failing `PRAGMA quick_check` (a locked file is never
moved). SQL only, one transaction per method.

`secure_delete` is on, and `scrub` empties the WAL after room text was removed (and once after
opening): at once for withdrawn text and rooms that are gone, at most every 10 minutes for trimmed
rows. It never waits for a busy database; the next call tries again.

## Trimming: what always holds

A **group** is one kind in one room. Kinds a member can cause at will (`BULK_KINDS`: message,
mention, overlap, conflict, file_shared) are bulk; the rest are rare. `trim.py` keeps these true:

1. **A row waiting for the brief is never removed.** So the queue is bounded where rows go in
   (`MAX_PENDING` per group): past it a row is stored as given up. The hourly caps are lower, so
   such an entry would have been refused anyway. Our own removal always queues.
2. **Rows are only removed to shrink their own group** to its newest `MAX_PER_GROUP`, or, for bulk
   kinds, to an equal share of `MAX_EVENTS`. A group smaller than its share loses nothing, so a
   flood pays with its own rows, and no flood of a bulk kind can touch a rare row.
3. **A group's mark is the highest number ever removed from it** (table `trimmed`), written in the
   same transaction. A cursor at or past the marks of the groups its query matches has missed
   nothing, so `read` resets exactly when a matching group's mark is past the cursor.

The table therefore holds at most `MAX_EVENTS` bulk rows, `MAX_PER_GROUP` rows per rare group, and
the waiting rows (a row that stops waiting is counted again at the next add). Only a flood of the same rare kind (thousands of join requests on one code) can
push out old rows of that kind, and only once the brief has dealt with them.

## Other tables

- `briefed` (what reached the brief) is separate, so trimming doesn't reset the hourly cap.
- `seen` (keys already handled) is what stops an old item coming back as news. It grows with the
  room's log and items, which are themselves kept. A `conflict:` key holds the time it was seen,
  so it never comes again and is dropped when its event is trimmed.

## Withdrawing

`withdraw(room, accepted)` blanks the member text of every row made from an item that isn't in
`accepted`, sets `withdrawn: true`, and takes it out of the unread counts and the brief queue. The
row keeps its number and place. Refusal can be temporary (a kick that arrives before the items it
names), so an item that is found again gets its text, unread state and brief place back (within
`MAX_PENDING`, as for a new row).

`forget_room` (the room is no longer ours) blanks every row of the room except our own removal,
marked `withdrawn = 2` so that nothing restores it.

Public API: `open_database`, `EventStore`, `Row`, `Query`, `Limits`, the `BRIEF_*` states.
Depends on: `events.model`, `owner_only`.
