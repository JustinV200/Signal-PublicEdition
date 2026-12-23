# rcs_tool.archive

The daemon watcher's (and the send checks') read-only view of gmcli's SQLite archive (`.state/gmcli/gmcli.db`).

gmcli's `--json` output has no insertion order, only message timestamps, and backfilled or delayed messages arrive with old ones. So the watcher reads the `messages` rowid directly. The agent-facing reads still go through gmcli.

## Public API

- `ArchiveReader(database)`: `max_position()`, `rows_after(position, limit) -> list[ArchiveRow]`, `saved_contacts() -> {participant_id: name}`, `send_targets() -> list[SendTarget]`. Each call opens the file with `mode=ro` and checks that the schema version is `SUPPORTED_SCHEMA_VERSION` (4, gmcli v1.2.0).
- `ArchiveRow`: position (rowid), message id, conversation id, sender id, body, MIME type, timestamp, is-from-me, is-group, participants.
- `SendTarget`: a conversation's id, is-group, participants, whether the owner ever posted in it, and its newest message time (for `rcs_tool.send`).
- `ArchiveError`: missing archive, wrong schema, or any SQLite error.

A saved contact is a `contacts` row with a `contact_id`. At T0 every contact without one had no name, apart from the owner's own rows.

## Depends on

`rcs_tool.engine` (`parse_participants`), the standard library's `sqlite3`.
