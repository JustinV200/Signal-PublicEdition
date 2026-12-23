"""Conversation ids as gmcli takes them: checked before they reach a command line."""

import re

# libgm ids are short tokens; never a leading "-", which a parser could take for a flag.
CONVERSATION_ID_PATTERN = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.:+=/@-]{0,199}$")


def check_conversation_id(conversation_id: object) -> str:
    """`conversation_id` if it's a valid id, else ValueError.

    Raises:
        ValueError: Not a string matching CONVERSATION_ID_PATTERN.
    """
    if not isinstance(conversation_id, str) or not CONVERSATION_ID_PATTERN.fullmatch(
        conversation_id
    ):
        raise ValueError("conversation_id must be an id from rcs_conversations or rcs_search")
    return conversation_id
