# rooms/shapes/room

One room as we stand in it: what we may do, our mode, the standing, the history and an action
preview. All of it is for display; the daemon decides what is allowed.

## Are we in this room?

`membership.py` is the only place that judges it. **Member is said only when the room list and
the /admin/view reply both say it, never by default.** The sync row can only take it away.

`own_words(listed, view, sync_row)` gives each source's word, or None when it can't be relied on:

- list: the entry's status; without a readable entry, the view's `index_status`.
- view: its `own_status`, or `ended` when the room has ended and we weren't kicked. None
  without a view, when a key is odd, or when it says `member` and has no member row for us.
- sync: the row's `own_status`.

`membership(listed, viewed, synced)`, first match wins: any `kicked` is removed; any `removed`
is left; any `ended` is ended; list and view both `member` with sync `member` or None is member;
only `member` and `pending` said, with a `pending`, is pending; anything else is unknown. So
`out` alone is unknown: the daemon also says it when the room's log can't be read.

Accepted limits:

- For up to 5 s after a change an honest member may see "Couldn't check", "Finishing your
  join" or, after being reinstated or a voided end, still "left" or "ended". The open room
  corrects itself on its next read. While the view can't be read, or the room's log is empty,
  it stays "Couldn't check".
- If our key is bound to another device, the view and sync row keep saying `member`, so for
  the 5 s before the list says `removed` the head can show it. Look again with "adopt room".

## API

`own_words`, `membership`, `is_unsettled`, `room_can`, `standing`, `your_mode`, `last_synced`,
`history_rows`, `action_preview`. Depends on `rooms.shapes` (`fields`, `people`, `told`).
