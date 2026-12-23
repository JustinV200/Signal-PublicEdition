"""ArchiveReader: the watcher's read-only view of gmcli's SQLite archive, in insertion order.

gmcli's --json output has no insertion order (only message timestamps, which
backfilled and delayed messages carry old values of), so the watcher reads the
`messages` table's rowid directly: an upsert of an existing message keeps its
rowid, and a new message gets a higher one. The database is opened with
`mode=ro`, and the schema version must be the one the pinned gmcli (v1.2.0)
writes, so a changed gmcli fails loudly instead of being misread.
T0 (2026-11-16): gmcli upserts with ON CONFLICT DO UPDATE and never deletes
messages or conversations, so rowids only grow, including on a re-pair re-sync
and backfill; this reader ran beside `sync --follow` (WAL) without errors.
"""

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from rcs_tool.engine import EngineError, Participant, parse_participants

# internal/store/schema.go schemaVersion in gmcli v1.2.0.
SUPPORTED_SCHEMA_VERSION = 4

_ROWS_SQL = """
    SELECT m.rowid, m.message_id, m.conversation_id, m.sender_id, COALESCE(m.body, ''),
           COALESCE(m.mime_type, ''), m.timestamp_ms, m.is_from_me,
           COALESCE(c.is_group, 0), COALESCE(c.participants_json, '[]')
      FROM messages m
      LEFT JOIN conversations c ON c.conversation_id = m.conversation_id
     WHERE m.rowid > ?
     ORDER BY m.rowid
     LIMIT ?
"""
# A contact with a contact_id is one saved in the owner's phone contacts. At T0 every
# other contact had no name except the owner's own (is_me) rows; an unsaved RCS
# sender's display name wasn't seen, and without a contact_id it wouldn't count.
_SAVED_SQL = "SELECT participant_id, name FROM contacts WHERE contact_id != '' AND name != ''"
# Every conversation with whether the owner ever posted in it and its newest message
# time: what rcs_send's recipient checks need (DESIGN.md 6.3).
_TARGETS_SQL = """
    SELECT c.conversation_id, COALESCE(c.is_group, 0), COALESCE(c.participants_json, '[]'),
           EXISTS(SELECT 1 FROM messages m
                   WHERE m.conversation_id = c.conversation_id AND m.is_from_me = 1),
           COALESCE((SELECT MAX(m.timestamp_ms) FROM messages m
                      WHERE m.conversation_id = c.conversation_id), 0)
      FROM conversations c
"""


class ArchiveError(Exception):
    """The archive is missing, unreadable, or written by an unsupported gmcli."""


@dataclass(frozen=True)
class ArchiveRow:
    """One message row with what the watcher needs from its conversation.

    Attributes:
        position: The row's insertion position (SQLite rowid).
        message_id: gmcli's message id (what the sent-ids ledger records).
        conversation_id: Its conversation.
        sender_id: The sender's participant id.
        body: Its text, "" when media-only.
        mime_type: Its media type, "" when text-only.
        timestamp_ms: When it was sent.
        is_from_me: The owner sent it.
        is_group: Its conversation is a group chat.
        participants: Its conversation's members.
    """

    position: int
    message_id: str
    conversation_id: str
    sender_id: str
    body: str
    mime_type: str
    timestamp_ms: int
    is_from_me: bool
    is_group: bool
    participants: tuple[Participant, ...]


@dataclass(frozen=True)
class SendTarget:
    """One conversation as the send checks see it.

    Attributes:
        conversation_id: Its id.
        is_group: It's a group chat.
        participants: Its members (participants_json; `is_me` is unreliable, see DESIGN.md).
        has_my_post: The owner has sent at least one message in it.
        last_message_ms: Its newest message's time, 0 when it has none.
    """

    conversation_id: str
    is_group: bool
    participants: tuple[Participant, ...]
    has_my_post: bool
    last_message_ms: int


class ArchiveReader:
    """Opens the archive read-only for each call, so it never holds a lock between polls."""

    def __init__(self, database: Path) -> None:
        """Args: database: gmcli's gmcli.db."""
        self._database = database

    def max_position(self) -> int:
        """The highest message position, 0 for an empty archive. Raises ArchiveError."""
        return self._query("SELECT COALESCE(MAX(rowid), 0) FROM messages", ())[0][0]

    def rows_after(self, position: int, limit: int) -> list[ArchiveRow]:
        """Up to `limit` rows past `position`, in insertion order. Raises ArchiveError."""
        return [_row(raw) for raw in self._query(_ROWS_SQL, (position, limit))]

    def saved_contacts(self) -> dict[str, str]:
        """Participant id to name, for contacts saved on the owner's phone. Raises ArchiveError."""
        return dict(self._query(_SAVED_SQL, ()))

    def send_targets(self) -> list[SendTarget]:
        """Every conversation, for rcs_send's recipient checks. Raises ArchiveError."""
        return [
            SendTarget(conversation_id, bool(group), _members(members), bool(mine), last_ms)
            for conversation_id, group, members, mine, last_ms in self._query(_TARGETS_SQL, ())
        ]

    def _query(self, sql: str, params: tuple) -> list[tuple]:
        if not self._database.exists():
            raise ArchiveError("no archive yet (not paired, or the first sync hasn't run)")
        uri = f"{self._database.resolve().as_uri()}?mode=ro"
        try:
            with closing(sqlite3.connect(uri, uri=True)) as connection:
                _check_schema(connection)
                return connection.execute(sql, params).fetchall()
        except sqlite3.Error as error:
            raise ArchiveError(f"can't read the archive: {error}") from error


def _check_schema(connection: sqlite3.Connection) -> None:
    version = connection.execute("SELECT MAX(version) FROM schema_version").fetchone()[0]
    if version != SUPPORTED_SCHEMA_VERSION:
        raise ArchiveError(
            f"archive schema {version} isn't the pinned gmcli's {SUPPORTED_SCHEMA_VERSION}"
        )


def _row(raw: tuple) -> ArchiveRow:
    position, message_id, conversation_id, sender_id, body, mime_type, timestamp_ms = raw[:7]
    from_me, group, members = raw[7:]
    return ArchiveRow(
        position=position,
        message_id=message_id,
        conversation_id=conversation_id,
        sender_id=sender_id,
        body=body,
        mime_type=mime_type,
        timestamp_ms=timestamp_ms,
        is_from_me=bool(from_me),
        is_group=bool(group),
        participants=_members(members),
    )


def _members(participants_json: str) -> tuple[Participant, ...]:
    """A conversation's members, or none for a malformed list.

    An alert then only loses its names, and a send check finds no one to allow.
    """
    try:
        return tuple(parse_participants(participants_json))
    except EngineError:
        return ()
