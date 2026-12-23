# rooms/bridge/feed

Follows the daemon's `/events/list` from a saved cursor. Each page becomes `room.changed`, activity rows and, at the end of the tick, `room.notice`; then the cursor is saved.

Public API: `Feed` (`poll()`), `RowLog` and `Record` (how rows are written), `CursorFile` and `CURSOR_FILE`.

- A crash between a page's rows and its cursor can repeat a row, never lose one. Only the daemon's "that isn't an event cursor" starts over; any other refusal keeps the cursor.
- A notice is held back once this PC saw the event more than 120 s ago (`seen_at`, never the sender's `ts`); at most 20 a tick. A withdrawn (blanked) event gives no notice and no row; the line about our own removal isn't blanked. An overlap or conflict row names whole paths and says "and more" when any was left out. Your own shared files give no notice; if `/admin/view` can't say who you are, the notice goes out and it isn't asked again for a minute.
- A notice carries the sender's short key and the thread (`chat`, `agent` or null); a join request's `who` is the joiner's own name.
- A page's rows are written at once. Each kind gets at most 20 rows an hour, then one "more changes in rooms" row until the hour is over; kicks aren't counted.

Files: `follow.py` (pages and cursor), `event.py` (one event to parts, row and notice), `rows.py` (the hourly limit), `cursor.py`.

Depends on `signal_console.rooms`, the bridge's `calls.py` and `parts.py`, and `signal_jsonstate`.
