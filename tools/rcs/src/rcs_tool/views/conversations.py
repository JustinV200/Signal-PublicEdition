"""The conversation list an agent reads (rcs_conversations), framed and capped."""

from typing import Any

from rcs_tool.engine import Conversation, Participant
from rcs_tool.views.caps import MAX_RESULT_CHARS, drop_oldest
from rcs_tool.views.framing import frame_texts
from rcs_tool.views.times import time_text

UNKNOWN_PARTICIPANT = "unknown"


def participant_label(participant: Participant) -> str:
    """A participant's name, else their number, else "unknown"."""
    return participant.name or participant.number or UNKNOWN_PARTICIPANT


def conversation_view(conversation: Conversation) -> dict[str, Any]:
    """One conversation as the agent sees it (the owner left out of participants)."""
    return {
        "id": conversation.id,
        "name": conversation.name,
        "is_group": conversation.is_group,
        "participants": [participant_label(p) for p in conversation.participants if not p.is_me],
        "last_message_time": time_text(conversation.last_message_ms),
        "unread": conversation.unread,
    }


def conversations_text(conversations: list[Conversation]) -> str:
    """The framed list, most recent first, least recent dropped past the result cap.

    Args:
        conversations: Most recently active first, as gmcli lists them.

    Returns:
        The trusted line and the framed JSON.
    """
    oldest_first = [conversation_view(c) for c in reversed(conversations)]
    kept, omitted = drop_oldest(oldest_first, MAX_RESULT_CHARS)
    return frame_texts({"conversations": kept[::-1], "omitted": omitted})
