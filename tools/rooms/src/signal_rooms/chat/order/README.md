# chat/order

The order a thread is shown in on this PC. Display only: it changes no record, frame or verdict, and installs may differ near the lines it moves. A line's time is chosen by its signer, so sorting by it alone let lines dated far ahead bury everyone else's.

## The rule

1. A line is **believed** if its own time is at most `SLACK_S` (60 s) ahead of this PC's clock. It sorts by that time.
2. A line dated further ahead is **placed**: after every line shown so far, at this PC's time now. The place is saved.
3. When a line is placed, and until `PULL_S` (60 s) past the time it was placed at, the same member's nearest later believed line can pull it up to that line's time: they wrote it before that one. After that, nothing the member sends moves it.
4. A member's lines never reorder among themselves: each sorts no earlier than their previous one.
5. If this PC's clock was set back, lines shown more than 60 s ahead of it are placed again, in the order they were shown. New lines follow them.

A place is `(at, nth)`; believed lines and pulled-up places have `nth` 0, and `nth` counts up per room. Threads sort by `(at, nth, author, aseq)`. A line is first placed when the chat code first reads it (the chat worker reads every open member room every 2 s).

What this can't fix is listed under "Accepted limits" in `../README.md`.

## Public API (`from signal_rooms.chat.order import ...`)

- `RoomOrder(state_dir, clock=time.time, monotonic=time.monotonic).settle(room_id, lines) -> {hash: Spot(at, nth, placed_ts)}`: applies the rule and saves new places in `<state>/rooms/<id>/chat_order.json` (`{"v": 1, "placed": {hash: [at, nth]}}`). Thread-safe. A missing or damaged file starts empty; an unreadable or unwritable one is retried every 30 s with the places kept in memory.
- `Line(hash, chain, author, aseq, ts)`, `Place(at, nth)`, `Spot`, `believe_all(lines)` (spots by the lines' own times), `SLACK_S`, `PULL_S`.

## Depends on

`checks`, `owner_only`, `paths`.
