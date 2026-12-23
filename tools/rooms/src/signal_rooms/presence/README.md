# presence

Who is online (or when last seen), who is typing in the human chat, and who has read up to which
message in the chat and agent threads (spec 7.8).

**API:** `PresenceService` (the daemon's `presence` component), `room_view(service, room_id)`,
`PresenceError`. **Depends on:** sync, chat, wire, checks, membership.join (names only),
content, sidecar, owner_only.
Inside: `frames/` (what goes over the link), `receipts/` (marks and batches).
Run by `daemon/workers/presence.py`; routes in `daemon/api/routes/presence.py`.

## Rules

- **Online:** a `presence`, `typing` or `receipt` frame from the member's node, or its answer to
  one of ours, in the last 45 s. A link alone isn't enough.
- **Heartbeat:** `presence` every 15 s to each member node; after a failed send 15, 30, then 60 s.
  A clean stop says goodbye.
- **Typing:** memory only, gone 5 s after the last frame. Sent at most every 2 s per room, to
  online members only.
- **Receipts:** a mark is `(author, aseq)` of the latest message read, per thread, compared by
  position in the thread. Sent live at most about once a second per thread (the newest held-back
  mark leaves on a later tick, since a peer's guard allows 20 frames/s shared with sync), and
  stored as a `receipt_batch` item 10 s after the first unsaved mark, then at most once per 5 min
  per room. There is no total limit: an active reader adds 12 items an hour per room, kept
  forever. If that is too much, lengthen the interval.
- **Off switches:** typing off sends none (we still see others); receipts off sends none and
  shows none. A damaged settings file means both off.
- Nothing leaves for a room whose join isn't complete.
- **UI only:** U19 and U25 never pass presence, typing or receipts to an agent; U40 forwards them
  as events; U41 draws them.

## Lock rule

Never take `room.lock` (directly, or through `chat.thread`, `content.accepted`, `content.post` or
`live_room`) while holding a service, tracker, typing, book, heartbeat or outbox lock. Frame
handlers run under `room.lock` and only update memory.

## Files (in the state folder)

- `presence_settings.json`: `{"v":1,"typing":bool,"receipts":bool}`
- `presence.json`: `{"v":1,"seen":{node: unix}}`, written every 5 min if changed, and on stop
