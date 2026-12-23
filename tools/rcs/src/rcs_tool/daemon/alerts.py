"""new_text_entry: the brief entry for one conversation's new incoming texts.

Kind `new`, untrusted (signal_brief frames it when rendering, so the text goes
in plain). One key per conversation, so a busy thread updates one entry
instead of piling up. Title and detail are cleaned of everything the brief's
checks reject and cut to its limits.
"""

import hashlib

from signal_brief import KEY_PATTERN, NewEntry

from rcs_tool.archive import ArchiveRow
from rcs_tool.views import clean_line, who_label

MAX_TITLE_CHARS = 140
MAX_DETAIL_CHARS = 600
KEY_PREFIX = "rcs:"
HASH_KEY_CHARS = 16
SOURCE = "rcs"
MEDIA_ONLY_DETAIL = "(a photo or file, no text)"


def brief_key(conversation_id: str) -> str:
    """`rcs:<id>`, or `rcs:<short hash of the id>` when that wouldn't be a valid brief key."""
    key = f"{KEY_PREFIX}{conversation_id}"
    if KEY_PATTERN.fullmatch(key):
        return key
    digest = hashlib.sha256(conversation_id.encode("utf-8")).hexdigest()[:HASH_KEY_CHARS]
    return f"{KEY_PREFIX}{digest}"


def new_text_entry(latest: ArchiveRow, saved_contacts: dict[str, str]) -> NewEntry:
    """The entry for a conversation, built from its newest incoming row.

    Args:
        latest: The newest new incoming row in the conversation.
        saved_contacts: Participant id to name, saved contacts only.

    Returns:
        The entry to append.
    """
    who = who_label(latest.is_group, latest.participants, latest.sender_id, saved_contacts)
    title = clean_line(f"Texts from {who}", MAX_TITLE_CHARS)
    detail = clean_line(latest.body, MAX_DETAIL_CHARS) or MEDIA_ONLY_DETAIL
    return NewEntry(
        kind="new",
        title=title,
        key=brief_key(latest.conversation_id),
        detail=detail,
        untrusted=True,
        source=SOURCE,
    )
