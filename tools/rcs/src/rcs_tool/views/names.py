"""who_label: how a conversation's other side is named, without trusting names other people set.

Used by new-text alerts (the brief's "Texts from <who>") and by the send log;
number_digits and unknown_number_label are shared with the send checks.
Only names from the owner's saved contacts appear. An unsaved person is "an
unknown number ending 1234" (last four digits only) or "an unknown sender". A
group is "a group chat", or "a group chat with Sam" when a member is a saved
contact; group names are never used, because members set them.
"""

import re
from collections.abc import Sequence

from rcs_tool.engine import Participant

UNKNOWN_SENDER = "an unknown sender"
GROUP_CHAT = "a group chat"
SHOWN_DIGITS = 4
_NON_DIGITS = re.compile(r"\D")


def who_label(
    is_group: bool,
    participants: Sequence[Participant],
    person_id: str,
    saved_contacts: dict[str, str],
) -> str:
    """The name for one side of a conversation.

    Args:
        is_group: The conversation is a group chat.
        participants: Its members.
        person_id: The participant to name in a 1:1 (the sender, or the recipient).
        saved_contacts: Participant id to name, saved contacts only.

    Returns:
        Uncleaned text (a saved contact's name may need cleaning).
    """
    if is_group:
        members = [
            saved_contacts[p.id] for p in participants if not p.is_me and p.id in saved_contacts
        ]
        return f"{GROUP_CHAT} with {members[0]}" if members else GROUP_CHAT
    if person_id in saved_contacts:
        return saved_contacts[person_id]
    return unknown_number_label(next((p.number for p in participants if p.id == person_id), ""))


def number_digits(text: str) -> str:
    """Just the digits of a phone number as written ("+1 (555) 555-0100" -> "15555550100")."""
    return _NON_DIGITS.sub("", text)


def unknown_number_label(number: str) -> str:
    """An unsaved number, masked to its last SHOWN_DIGITS digits; UNKNOWN_SENDER with none."""
    digits = number_digits(number)
    if not digits:
        return UNKNOWN_SENDER
    return f"an unknown number ending {digits[-SHOWN_DIGITS:]}"
