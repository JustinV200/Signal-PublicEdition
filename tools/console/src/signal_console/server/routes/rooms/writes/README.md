# server/routes/rooms/writes

The rooms write routes, `POST /api/rooms/…`. What each does is in `rooms/actions`.

- `common.py`: `action_route(action)`. A route can't choose its door: every one is LOCAL, because a write may sign or ask and the phone does neither.
- `asking.py`: the writes that can raise a dialog, and `GET …/share-file?share=`, a waiting file's bytes to save.
- `plain.py`: the writes without a dialog, and the held ones (501 `not_built`).
- `settings.py`: relays (the rooms CLI) and the typing and receipt switches.
- `skill_import.py`: a reviewed waiting import into a room.

Success is 200 `{ok: true, …}`; a dialog that didn't end in Allow is 200 `{ok: false, denied: true, timedOut, words}`; everything else is `{error, code, …}`.
