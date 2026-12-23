"""Who rcs_send and rcs_send_new may text (DESIGN.md 6.3 and 8).

Allowed: a 1:1 conversation with one saved contact, or a group chat the owner has
posted in themselves. Refused: the owner channel, any conversation with only
the owner's own numbers in it, strangers (an unsaved 1:1), groups they never posted
in, and for rcs_send_new an unknown number, a too-short or ambiguous name, or a
contact with no existing 1:1 (gmcli can't create conversations). The owner's own
numbers come from rcs.toml `owner.numbers`, plus any `is_me` member;
participants_json's `is_me` alone is unreliable (P3-T0). Option (b)'s
agent-line rules aren't here: rcs runs option (a), the self-chat.
Every refusal carries a fixed code (all the send log keeps), a message for the
agent, and the masked label the send log uses. An ambiguous name lists the
matching contacts' names and 1:1 conversation ids, never their numbers.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from rcs_tool.archive import SendTarget
from rcs_tool.engine import Participant
from rcs_tool.send.name_match import MIN_NAME_QUERY_CHARS, fold, match_names
from rcs_tool.views import frame_texts, number_digits, unknown_number_label, who_label

UNKNOWN_RECIPIENT = "an unknown recipient"
OWN_CHANNEL = "the owner"
NOT_ALLOWED = (
    "Not sent: rcs only texts a saved contact 1:1 or a group the owner has posted in themselves."
)
OWN_REFUSED = "Not sent: that's the owner. Use rcs_notify to text the owner."
NOT_IN_STORE = "Not sent: no conversation with that id in the store (see rcs_conversations)."
UNKNOWN_CONTACT = "Not sent: that isn't one of the owner's saved contacts."
NO_CONVERSATION = (
    "Not sent: there's no existing conversation with that contact; start one from the phone. "
    "(rcs can't create conversations yet.)"
)
AMBIGUOUS = (
    "Not sent: more than one saved contact matches. Use rcs_send with one of these "
    "conversation ids instead (null: no conversation yet):"
)
TOO_SHORT = f"Not sent: give at least {MIN_NAME_QUERY_CHARS} letters of the contact's name."
# Candidates an ambiguous refusal lists before "and N more".
MAX_CANDIDATES = 5
# Fewer digits than this can't be a phone number.
MIN_NUMBER_DIGITS = 7
# A number this long or longer may match one written with a country code in front.
NATIONAL_DIGITS = 10
_NUMBER_LIKE = re.compile(r"^\+?[\d\s().-]+$")


class RefusalCode(StrEnum):
    """Why a send didn't happen, as sends.jsonl records it (never any contact data)."""

    DISABLED = "DISABLED"
    BAD_CONFIG = "BAD_CONFIG"
    NO_OWN_NUMBERS = "NO_OWN_NUMBERS"
    NO_ARCHIVE = "NO_ARCHIVE"
    NO_STATE = "NO_STATE"
    OWN = "OWN"
    NOT_ALLOWED = "NOT_ALLOWED"
    NOT_IN_STORE = "NOT_IN_STORE"
    UNKNOWN = "UNKNOWN"
    TOO_SHORT = "TOO_SHORT"
    AMBIGUOUS = "AMBIGUOUS"
    NO_CONVERSATION = "NO_CONVERSATION"
    EMPTY = "EMPTY"
    TOO_LONG = "TOO_LONG"
    CAPPED = "CAPPED"
    DENIED = "DENIED"
    FAILED = "FAILED"


class SendRefused(ValueError):
    """A send that won't happen. str() is the message for the agent.

    Attributes:
        code: The fixed RefusalCode the send log records.
        label: The recipient as the send log names it (who_label rules, masked).
    """

    def __init__(self, code: RefusalCode, message: str, label: str = UNKNOWN_RECIPIENT) -> None:
        """Args: code: the fixed reason; message: what the agent sees; label: the masked
        recipient."""
        super().__init__(message)
        self.code = code
        self.label = label


@dataclass(frozen=True)
class Recipient:
    """An allowed conversation.

    Attributes:
        conversation_id: Where the text goes.
        label: Who it reaches, masked (uncleaned).
    """

    conversation_id: str
    label: str


@dataclass(frozen=True)
class Directory:
    """What the checks look at, read once per send.

    Attributes:
        targets: Every conversation in the store.
        saved_contacts: Participant id to name, saved contacts only.
        own_numbers: The owner's own numbers (rcs.toml owner.numbers).
        channel_id: The owner channel, or None when unset.
    """

    targets: Sequence[SendTarget]
    saved_contacts: dict[str, str]
    own_numbers: tuple[str, ...]
    channel_id: str | None


def check_conversation(directory: Directory, conversation_id: str) -> Recipient:
    """The recipient behind `conversation_id`, if rcs may text it.

    Raises:
        SendRefused: Not allowed (see the module docstring).
    """
    if conversation_id == directory.channel_id:
        raise SendRefused(RefusalCode.OWN, OWN_REFUSED, OWN_CHANNEL)
    target = next((t for t in directory.targets if t.conversation_id == conversation_id), None)
    if target is None:
        raise SendRefused(RefusalCode.NOT_IN_STORE, NOT_IN_STORE)
    others = _others(target.participants, directory.own_numbers)
    person_id = others[0].id if len(others) == 1 else ""
    label = who_label(target.is_group, target.participants, person_id, directory.saved_contacts)
    if not others:
        raise SendRefused(RefusalCode.OWN, OWN_REFUSED, OWN_CHANNEL)
    if target.is_group:
        if not target.has_my_post:
            raise SendRefused(RefusalCode.NOT_ALLOWED, NOT_ALLOWED, label)
    elif len(others) != 1 or person_id not in directory.saved_contacts:
        raise SendRefused(RefusalCode.NOT_ALLOWED, NOT_ALLOWED, label)
    return Recipient(conversation_id, label)


def resolve_new(directory: Directory, recipient: str) -> Recipient:
    """The existing 1:1 conversation with the saved contact named or numbered `recipient`.

    Args:
        directory: The store's conversations and contacts.
        recipient: A saved contact's number, or name (name_match.py's rules, at least
            MIN_NAME_QUERY_CHARS characters).

    Raises:
        SendRefused: Unknown, too short, ambiguous, the owner, or no existing 1:1.
    """
    query = recipient.strip()
    people = _saved_people(directory)
    if _looks_like_number(query):
        if any(_same_number(query, own) for own in directory.own_numbers):
            raise SendRefused(RefusalCode.OWN, OWN_REFUSED, OWN_CHANNEL)
        matches = [p for p in people if _same_number(query, p.number)]
        unknown_label = unknown_number_label(query)
    else:
        if len("".join(fold(query).split())) < MIN_NAME_QUERY_CHARS:  # letters only
            raise SendRefused(RefusalCode.TOO_SHORT, TOO_SHORT)
        matches = match_names(people, query, directory.saved_contacts)
        unknown_label = UNKNOWN_RECIPIENT
    if not matches:
        raise SendRefused(RefusalCode.UNKNOWN, UNKNOWN_CONTACT, unknown_label)
    if len(matches) > 1:
        raise SendRefused(RefusalCode.AMBIGUOUS, _ambiguous_message(directory, matches))
    chat_id = _newest_one_to_one(directory, matches[0])
    if chat_id is None:
        name = directory.saved_contacts[matches[0].id]
        raise SendRefused(RefusalCode.NO_CONVERSATION, NO_CONVERSATION, name)
    return check_conversation(directory, chat_id)


def _ambiguous_message(directory: Directory, matches: list[Participant]) -> str:
    """AMBIGUOUS, then up to MAX_CANDIDATES names with 1:1 ids (framed), then how many more."""
    candidates = [
        {
            "name": directory.saved_contacts[person.id],
            "conversation_id": _newest_one_to_one(directory, person),
        }
        for person in matches[:MAX_CANDIDATES]
    ]
    message = f"{AMBIGUOUS}\n{frame_texts(candidates)}"
    hidden = len(matches) - MAX_CANDIDATES
    return f"{message}\nand {hidden} more" if hidden > 0 else message


def _newest_one_to_one(directory: Directory, person: Participant) -> str | None:
    """The id of the newest 1:1 whose only other member is `person`, or None."""
    chats = [
        t
        for t in directory.targets
        if not t.is_group
        and [p.id for p in _others(t.participants, directory.own_numbers)] == [person.id]
    ]
    return max(chats, key=lambda t: t.last_message_ms).conversation_id if chats else None


def _saved_people(directory: Directory) -> list[Participant]:
    """Each saved contact met in any conversation, once per participant id, never the owner."""
    people: dict[str, Participant] = {}
    for target in directory.targets:
        for member in _others(target.participants, directory.own_numbers):
            if member.id in directory.saved_contacts:
                people.setdefault(member.id, member)
    return list(people.values())


def _others(participants: Sequence[Participant], own_numbers: tuple[str, ...]) -> list[Participant]:
    """Members who aren't the owner (neither `is_me` nor one of their numbers)."""
    return [
        p
        for p in participants
        if not p.is_me and not any(_same_number(p.number, own) for own in own_numbers)
    ]


def _looks_like_number(text: str) -> bool:
    return bool(_NUMBER_LIKE.fullmatch(text)) and len(number_digits(text)) >= MIN_NUMBER_DIGITS


def _same_number(first: str, second: str) -> bool:
    """Equal digits, or one is the other with a country code in front (10+ digits)."""
    a, b = number_digits(first), number_digits(second)
    if not a or not b:
        return False
    shorter, longer = sorted((a, b), key=len)
    return a == b or (len(shorter) >= NATIONAL_DIGITS and longer.endswith(shorter))
