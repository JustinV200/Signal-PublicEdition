# rooms/power

What the console may send to the rooms daemon. The daemon opens no dialog, so this is the last check before something is signed, gives power or deletes for others.

- `paths.py`: every daemon path the console may call, with its kind. **A new path needs a line here**, reads included. `PHONE_PATHS` is all the phone door may send: named reads and three writes (a chat line and its own two read marks).
- `client.py` `GuardedClient`: the only client routes get. An ASKS path goes through `write` only with a quiet body (one that takes something away; for `/admin/grant` and `powers`, exactly a revoke and an empty list; for `/code/repos/rules` and `/code/share/answer`, exactly `shared: false` and `allow: false`). `write_if_no_dialog` is for `/admin/reinstate`, `setting`, `grant` and `powers`: it reads the daemon's preview and sends only on `allowed: true` and `needs_dialog: false`, else returns None and the route uses the gate. `remove_picks` removes tool picks without a dialog; it can't add. While picks remain it sends the read's `rev` as `was`, so the daemon refuses if they changed in between.
- `gate.py` `Gate.ask_then_write(path, ask)`, ASKS paths only: `ask` returns `(body, question)`. One rooms dialog at a time; after Allow both are built again, under the setting's lock, and must be the same. The first body is the one sent. Raises `Denied`, `NoAnswer` (sent, outcome unknown; never retried) or a `RoomsError` (nothing sent).
- `question.py` `Question`, `said`: our lines first, other people's text labelled and last. A text the dialog would cut, change or scroll is refused.
- `visible.py` `visible`, `is_plain`: hidden characters written out, or detected.
- `locks.py` `RoomLocks.of(room, daemon_path)`: hold it around any read, merge and write, reading through `read_under_lock`. Never while a dialog is up, never two at once. A turn-off takes it too, and opens no dialog. Never wrap `write_if_no_dialog` in `read_under_lock`: it has its own time limits, and being cut off could say nothing changed after the write was sent.
- `shown.py` `ShownSkills`: the skill reviews handed to a page, and (a second one) the waiting files.

Depends on `signal_confirm` (`sanitize_text`), `signal_console.actions` (`is_invisible`), `rooms.daemon` and `rooms.errors`. It never imports `rooms.service` or `signal_console.server`.
