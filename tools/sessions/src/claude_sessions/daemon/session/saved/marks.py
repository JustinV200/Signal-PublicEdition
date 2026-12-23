"""The "conversations" map of agents.json: which record gets which room mark, and what is
remembered when records are saved.

The marks and the memory itself are daemon.room_mark; this is what needs records.
"""

from collections.abc import Iterable

from claude_sessions.daemon.room_mark import (
    UNKNOWN_ROOM,
    UNREADABLE,
    Cause,
    Conversation,
    ConversationMemory,
    RoomMark,
    clean_room,
)
from claude_sessions.daemon.session.record import AgentRole, SessionRecord

# Room agents' and requests' conversations are never reopened, and room_origin marks
# their record on load, so they aren't remembered.
_ROOM_ROLES = (AgentRole.ROOM_AGENT, AgentRole.ROOM_REQUEST)


class Conversations:
    """The store's conversation memory, applied to records."""

    def __init__(self, memory: ConversationMemory | None = None) -> None:
        """Args: memory: What is remembered so far."""
        self._memory = memory or ConversationMemory()

    @classmethod
    def restore(
        cls, records: list[SessionRecord], data: dict, key: str, now: float
    ) -> "Conversations":
        """Read the map from a decoded file and give each loaded record its mark.

        Args:
            records: The loaded records; changed in place.
            data: The whole decoded file.
            key: The map's top-level key.
            now: The current time (epoch s).

        Returns:
            The memory the file holds.
        """
        has_key = key in data
        is_damaged = has_key and not isinstance(data[key], dict)
        memory = ConversationMemory.from_json(data.get(key), now)
        for record in records:
            _restore_mark(record, memory.get(record.claude_session_id), has_key, is_damaged)
        return cls(memory)

    def get(self, claude_session_id: str) -> Conversation | None:
        """What is remembered about a conversation, or None."""
        return self._memory.get(claude_session_id)

    def note(self, records: list[SessionRecord]) -> None:
        """Remember every record's conversation, then give each record its conversation's mark.

        So a new Claude id (a clear, a handoff restart) gets the record's mark in the
        same write that stores the id, and no code path has to copy it.
        """
        own = [record for record in records if record.role not in _ROOM_ROLES]
        for record in own:
            self._memory.note(
                record.claude_session_id,
                record.room_mark,
                record.owner_request,
                record.updated_at,
            )
        # After all are noted: two records on one conversation both get its mark.
        for record in own:
            record.add_mark(self._memory.get(record.claude_session_id).mark)

    def prune(self, records: Iterable[SessionRecord]) -> None:
        """Forget old conversations past the limit, never those of `records`."""
        self._memory.prune({record.claude_session_id for record in records})

    def to_json(self) -> dict:
        """The map as saved."""
        return self._memory.to_json()


def _restore_mark(
    record: SessionRecord, entry: Conversation | None, has_key: bool, is_damaged: bool
) -> None:
    """One loaded record's mark: its entry's, else room_origin's, else unreadable."""
    if entry is not None:
        record.add_mark(entry.mark)
        record.owner_request = entry.owner_request
    origin = record.room_origin
    if origin is not None and (record.room_mark is None or not record.room_mark.does_spread):
        room = None if origin == UNKNOWN_ROOM else clean_room(origin)
        record.add_mark(RoomMark(Cause.ROOM_TEXT, room, at=record.created_at))
    elif has_key and (
        is_damaged or (entry is None and origin is None and record.role not in _ROOM_ROLES)
    ):
        record.add_mark(UNREADABLE)
