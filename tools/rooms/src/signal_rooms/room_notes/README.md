# room_notes

Short notes this PC keeps about a room (decisions, facts, who does what), so the room agent still has them after a Clear or Compact. Now and then a Haiku run in an empty folder at Read-only agent trust reads the new lines and says what to add or drop. A room whose agent this PC hasn't used for 30 days starts none, and there are at most 40 a day.

The notes go into every agent prompt inside the data frame. In Full trust they are also written to `source-of-truth.md` in the room folder, which never syncs. State is `<state>/rooms/<id>/notes.json`.

A note's authors are the keys that signed the lines it cites, never a name written in text. Notes can be wrong, shaped by a member on purpose, or differ between PCs; they grant nothing.

## API

`RoomNotes(context, sessions)` (component `room_notes`): `notes(room_id)`, `tick(room_id)`. `Note(id, text, sources, at)`.

## Depends on

`agent` (ids, rules, the frame tag), `chat`, `sessions_cli`, `files`, `log.rules`, `checks`, `owner_only`, `paths`. `agent` imports only the `Note` type from here. Driven by `daemon/workers/room_notes.py`.
