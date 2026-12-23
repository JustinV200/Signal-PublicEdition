# rooms/actions

What each rooms write route does, without the web server: `server/routes/rooms/writes` turns an `Action` into a route.

- `model.py`: `Call` (one request), `Action`, and `sent`: **every plain write goes through it** (`call.write` does), so a lost reply answers "Couldn't tell whether it happened" and is never retried. `unreadable(path)` is for an answer that makes no sense.
- `one_call.py` `one_call`: check the fields, write once, shape the reply.
- `take_back.py`: every turn-off. No read, no dialog.
- `also.py` `also_of`: what an `/admin/` write changed besides what was asked.
- `takes.py`: value checks. They never alter what the page sent.
- `plain/`: the rows that need no dialog. `held.py`: the routes that answer `not_built`. `plain/recovery.py` hands the waiting recovery code to the page and nowhere else: no row, log, event or error.
- `asking/`: the rows that can raise a desktop dialog (its own README).

A new daemon path needs a line in `rooms/power/paths.py` first.

Depends on `rooms`, `rooms.errors`, `rooms.power`, `rooms.reads` and `rooms.shapes`; never on `signal_console.server`.
