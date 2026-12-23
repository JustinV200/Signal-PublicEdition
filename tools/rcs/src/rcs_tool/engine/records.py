"""Records parsed from gmcli v1.2.0's --json output, checked field by field.

Shapes come from gmcli's source (internal/store: Conversation, Message,
SearchHit; cmd/doctor.go: doctorReport) and were checked against a real paired
store at T0 (2026-11-16). Any missing or mistyped field raises BAD_OUTPUT, so a
changed gmcli fails loudly instead of feeding agents garbage. Fields not used
here (source_platform, status, pinned, archived, updated_at, media_id, snippet)
are ignored.
"""

import json
from dataclasses import dataclass
from typing import Any

from rcs_tool.engine.errors import EngineError, EngineErrorKind


@dataclass(frozen=True)
class Participant:
    """One member of a conversation (participants_json inside a conversation row)."""

    id: str
    name: str
    number: str
    is_me: bool


@dataclass(frozen=True)
class Conversation:
    """One conversation. gmcli keeps an unread flag, not a count, and no snippet."""

    id: str
    name: str
    is_group: bool
    participants: tuple[Participant, ...]
    last_message_ms: int
    unread: bool


@dataclass(frozen=True)
class Reaction:
    """One emoji on a message and how many people sent it."""

    emoji: str
    count: int


@dataclass(frozen=True)
class Message:
    """One message. body is "" for media-only messages; mime_type is "" without media."""

    id: str
    conversation_id: str
    sender_id: str
    body: str
    timestamp_ms: int
    is_from_me: bool
    mime_type: str
    reactions: tuple[Reaction, ...]


@dataclass(frozen=True)
class SearchHit:
    """One full-text search match."""

    message_id: str
    conversation_id: str
    body: str
    timestamp_ms: int
    is_from_me: bool


@dataclass(frozen=True)
class DoctorReport:
    """The parts of `gmcli doctor` rcs uses.

    last_sync_ms is None when nothing synced yet (health.data_evidence_ms is 0).
    """

    paired: bool
    session_exists: bool
    health_status: str
    phone: str
    transport: str
    invalidation: str
    last_sync_ms: int | None


def parse_conversations(data: Any) -> list[Conversation]:
    """`chats list` output. Raises EngineError(BAD_OUTPUT) on a bad shape."""
    return [parse_conversation(item) for item in _list(data)]


def parse_conversation(data: Any) -> Conversation:
    """One conversation object (`chats list` item, `chats show` .conversation)."""
    obj = _object(data)
    return Conversation(
        id=_get(obj, "conversation_id", str),
        name=_get(obj, "name", str),
        is_group=_get(obj, "is_group", bool),
        participants=tuple(parse_participants(_get(obj, "participants_json", str))),
        last_message_ms=_get(obj, "last_message_time_ms", int),
        unread=_get(obj, "unread", bool),
    )


def parse_participants(participants_json: str) -> list[Participant]:
    """The JSON array gmcli stores in participants_json (internal/sync participantsJSON)."""
    try:
        items = json.loads(participants_json or "[]")
    except ValueError:
        raise EngineError(EngineErrorKind.BAD_OUTPUT) from None
    participants = []
    for item in _list(items):
        obj = _object(item)
        number = _get(obj, "e164", str, "") or _get(obj, "formatted_number", str, "")
        participants.append(
            Participant(
                id=_get(obj, "id", str),
                name=_get(obj, "name", str, ""),
                number=number,
                is_me=_get(obj, "is_me", bool, False),
            )
        )
    return participants


def parse_messages(data: Any) -> list[Message]:
    """`messages list` output, in gmcli's order."""
    return [_parse_message(item) for item in _list(data)]


def parse_search_hits(data: Any) -> list[SearchHit]:
    """`messages search` output, newest first."""
    hits = []
    for item in _list(data):
        obj = _object(item)
        hits.append(
            SearchHit(
                message_id=_get(obj, "message_id", str),
                conversation_id=_get(obj, "conversation_id", str),
                body=_get(obj, "body", str),
                timestamp_ms=_get(obj, "timestamp_ms", int),
                is_from_me=_get(obj, "is_from_me", bool),
            )
        )
    return hits


def parse_doctor(data: Any) -> DoctorReport:
    """`doctor` output (printed even when it exits 1 for reported issues)."""
    obj = _object(data)
    health = _object(obj.get("health", {}))
    return DoctorReport(
        paired=_get(obj, "paired", bool),
        session_exists=_get(obj, "session_exists", bool),
        health_status=_get(obj, "health_status", str),
        phone=_get(health, "phone", str, "unknown"),
        transport=_get(health, "transport", str, "unknown"),
        invalidation=_get(health, "invalidation", str, ""),
        # When sync last got data from the phone or relay; it advances while follow runs.
        # Not last_event_time (an event's own timestamp, a day stale at T0) nor
        # last_sync_activity_time (stops at the initial sync's end).
        last_sync_ms=_get(health, "data_evidence_ms", int, 0) or None,
    )


def _parse_message(item: Any) -> Message:
    obj = _object(item)
    return Message(
        id=_get(obj, "message_id", str),
        conversation_id=_get(obj, "conversation_id", str),
        sender_id=_get(obj, "sender_id", str),
        body=_get(obj, "body", str, ""),
        timestamp_ms=_get(obj, "timestamp_ms", int),
        is_from_me=_get(obj, "is_from_me", bool),
        mime_type=_get(obj, "mime_type", str, ""),
        reactions=_parse_reactions(_get(obj, "reactions_json", str, "")),
    )


def _parse_reactions(reactions_json: str) -> tuple[Reaction, ...]:
    """reactions_json is [{"emoji": "...", "participants": [ids]}] (internal/sync reactionsJSON)."""
    if not reactions_json:
        return ()
    try:
        items = json.loads(reactions_json)
    except ValueError:
        raise EngineError(EngineErrorKind.BAD_OUTPUT) from None
    reactions = []
    for item in _list(items):
        obj = _object(item)
        who = obj.get("participants") or []
        count = len(who) if isinstance(who, list) else 0
        reactions.append(Reaction(_get(obj, "emoji", str), count))
    return tuple(reactions)


def _list(data: Any) -> list:
    if not isinstance(data, list):
        raise EngineError(EngineErrorKind.BAD_OUTPUT)
    return data


def _object(data: Any) -> dict:
    if not isinstance(data, dict):
        raise EngineError(EngineErrorKind.BAD_OUTPUT)
    return data


_MISSING = object()


def _get(obj: dict, key: str, kind: type, default: Any = _MISSING) -> Any:
    """obj[key] if it has type `kind`; `default` when absent (or null) and one is given."""
    value = obj.get(key)
    if value is None and default is not _MISSING:
        return default
    # bool is an int subclass, so an int field must not accept true/false.
    is_wrong_bool = kind is int and isinstance(value, bool)
    if not isinstance(value, kind) or is_wrong_bool:
        raise EngineError(EngineErrorKind.BAD_OUTPUT)
    return value
