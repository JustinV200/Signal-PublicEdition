"""A gmcli-shaped SQLite archive for watcher tests: the columns rcs reads, schema version 4.

Built from gmcli v1.2.0's internal/store/schema.go, keeping only the tables
and columns the archive reader queries.
"""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

_SCHEMA = """
CREATE TABLE schema_version (version INTEGER PRIMARY KEY);
INSERT INTO schema_version (version) VALUES (1), (2), (3), (4);
CREATE TABLE conversations (
    conversation_id TEXT PRIMARY KEY, name TEXT NOT NULL DEFAULT '',
    is_group INTEGER NOT NULL DEFAULT 0, participants_json TEXT NOT NULL DEFAULT '[]');
CREATE TABLE messages (
    message_id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL, sender_id TEXT NOT NULL,
    body TEXT, timestamp_ms INTEGER NOT NULL, is_from_me INTEGER NOT NULL DEFAULT 0,
    mime_type TEXT);
CREATE TABLE contacts (
    participant_id TEXT PRIMARY KEY, contact_id TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL DEFAULT '', e164 TEXT NOT NULL DEFAULT '');
"""


class FakeArchive:
    """Writes rows the way gmcli's sync would."""

    def __init__(self, database: Path) -> None:
        """Create the database with the schema."""
        self.database = database
        self._run(_SCHEMA, script=True)

    def conversation(self, conversation_id: str, members: list[dict], group: bool = False) -> None:
        """A conversation; members are {"id", "name", "e164", "is_me"} like participants_json."""
        self._run(
            "INSERT INTO conversations VALUES (?, ?, ?, ?)",
            (conversation_id, "Free money, reply now", int(group), json.dumps(members)),
        )

    def contact(self, participant_id: str, name: str, contact_id: str = "") -> None:
        """An address-book row; a contact_id marks a contact saved on the phone."""
        self._run("INSERT INTO contacts VALUES (?, ?, ?, '')", (participant_id, contact_id, name))

    def message(self, message_id: str, conversation_id: str, sender_id: str, **fields) -> None:
        """A message; fields: body, timestamp_ms (required), is_from_me, mime_type."""
        self._run(
            "INSERT INTO messages VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                message_id,
                conversation_id,
                sender_id,
                fields.get("body"),
                fields["timestamp_ms"],
                int(fields.get("is_from_me", False)),
                fields.get("mime_type"),
            ),
        )

    def _run(self, sql: str, params: tuple = (), script: bool = False) -> None:
        with closing(sqlite3.connect(self.database)) as connection, connection:
            if script:
                connection.executescript(sql)
            else:
                connection.execute(sql, params)
