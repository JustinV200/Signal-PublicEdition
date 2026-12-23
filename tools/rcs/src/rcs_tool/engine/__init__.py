"""Public API of rcs_tool.engine: run the pinned gmcli and parse its JSON."""

from rcs_tool.engine.errors import MESSAGES, EngineError, EngineErrorKind
from rcs_tool.engine.ids import check_conversation_id
from rcs_tool.engine.records import (
    Conversation,
    DoctorReport,
    Message,
    Participant,
    Reaction,
    SearchHit,
    parse_conversation,
    parse_conversations,
    parse_doctor,
    parse_messages,
    parse_participants,
    parse_search_hits,
)
from rcs_tool.engine.runner import READ_ONLY_FLAG, WRITABLE_FLAG, Engine
from rcs_tool.engine.send import SendReceipt, send_text

__all__ = [
    "MESSAGES",
    "READ_ONLY_FLAG",
    "WRITABLE_FLAG",
    "Conversation",
    "DoctorReport",
    "Engine",
    "EngineError",
    "EngineErrorKind",
    "Message",
    "Participant",
    "Reaction",
    "SearchHit",
    "SendReceipt",
    "check_conversation_id",
    "parse_conversation",
    "parse_conversations",
    "parse_doctor",
    "parse_messages",
    "parse_participants",
    "parse_search_hits",
    "send_text",
]
