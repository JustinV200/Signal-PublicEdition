"""The messages an agent reads (rcs_read, rcs_search), framed and capped.

Each text is cut to MAX_MESSAGE_CHARS, and a result past MAX_RESULT_CHARS drops
its oldest messages first. Texted codes are shown as they are (the owner's
decision: agents may read 2FA codes).
"""

from typing import Any

from rcs_tool.engine import Conversation, Message, SearchHit
from rcs_tool.views.caps import MAX_MESSAGE_CHARS, MAX_RESULT_CHARS, cap_text, drop_oldest
from rcs_tool.views.conversations import UNKNOWN_PARTICIPANT, conversation_view, participant_label
from rcs_tool.views.framing import frame_texts
from rcs_tool.views.times import time_text

SELF_LABEL = "me"


def read_text(conversation: Conversation, messages: list[Message]) -> str:
    """One conversation's messages, framed.

    Args:
        conversation: Its header (for participant names).
        messages: Oldest first.

    Returns:
        The trusted line and the framed JSON.
    """
    names = {p.id: participant_label(p) for p in conversation.participants}
    views = [_message_view(message, names) for message in messages]
    kept, omitted = drop_oldest(views, MAX_RESULT_CHARS)
    data = {
        "conversation": conversation_view(conversation),
        "messages": kept,
        "older_messages_omitted": omitted,
    }
    return frame_texts(data)


def search_text(hits: list[SearchHit], conversation_names: dict[str, str]) -> str:
    """Search matches, newest first, framed.

    Args:
        hits: Newest first, as gmcli returns them.
        conversation_names: Conversation id to name, for the ones known.

    Returns:
        The trusted line and the framed JSON.
    """
    views = [_hit_view(hit, conversation_names) for hit in reversed(hits)]
    kept, omitted = drop_oldest(views, MAX_RESULT_CHARS)
    return frame_texts({"matches": kept[::-1], "older_matches_omitted": omitted})


def _message_view(message: Message, names: dict[str, str]) -> dict[str, Any]:
    sender = SELF_LABEL if message.is_from_me else names.get(message.sender_id, UNKNOWN_PARTICIPANT)
    return {
        "id": message.id,
        "time": time_text(message.timestamp_ms),
        "sender": sender,
        "is_me": message.is_from_me,
        "text": cap_text(message.body, MAX_MESSAGE_CHARS),
        # gmcli's store keeps only the media's MIME type, no file name or size.
        "media_type": message.mime_type or None,
        "reactions": [{"emoji": r.emoji, "count": r.count} for r in message.reactions],
    }


def _hit_view(hit: SearchHit, conversation_names: dict[str, str]) -> dict[str, Any]:
    return {
        "message_id": hit.message_id,
        "conversation_id": hit.conversation_id,
        "conversation_name": conversation_names.get(hit.conversation_id, ""),
        "time": time_text(hit.timestamp_ms),
        "is_me": hit.is_from_me,
        "text": cap_text(hit.body, MAX_MESSAGE_CHARS),
    }
