"""The owner channel: the one conversation whose own (is_from_me) rows are the owner's commands.

Option (a), the self-chat (DESIGN.md 9.1). `rcs owner set-channel ID` picks it
once and stores the id in .state/owner.json, under the rcs lock. A group is
refused, and so is any conversation with a number other than the owner's own
(rcs.toml `owner.numbers`). Numbers, not participants_json's `is_me`, decide:
at P3-T0 the owner's own number showed is_me false in many chats.
"""

import re
from datetime import datetime

from signal_jsonstate import read_json_object, state_lock, write_json_atomic

from rcs_tool.config import OwnerSettings, StatePaths
from rcs_tool.engine import (
    Conversation,
    Engine,
    EngineError,
    EngineErrorKind,
    check_conversation_id,
    parse_conversation,
)

_KEY = "channel_id"
_NON_DIGITS = re.compile(r"\D")


class ChannelError(ValueError):
    """The conversation can't be the owner channel. The message says why (no message text)."""


def load_channel_id(paths: StatePaths) -> str | None:
    """The owner channel's conversation id, or None when none is set.

    Raises:
        StateFileError: owner.json exists but can't be read.
    """
    channel_id = read_json_object(paths.owner).get(_KEY)
    return channel_id if isinstance(channel_id, str) and channel_id else None


def set_channel(
    engine: Engine, paths: StatePaths, owner: OwnerSettings, conversation_id: str, now: datetime
) -> None:
    """Check `conversation_id` and make it the owner channel.

    Args:
        engine: Runs gmcli (read-only `chats show`).
        paths: Where owner.json goes.
        owner: rcs.toml [owner], for the owner's own numbers.
        conversation_id: The self-chat's id.
        now: Aware current time, recorded with the id.

    Raises:
        ValueError: A malformed id.
        ChannelError: No owner.numbers, a group, or someone else in the conversation.
        EngineError: gmcli failed (NOT_FOUND for an unknown id).
        StateFileError: owner.json couldn't be written.
    """
    check_conversation_id(conversation_id)
    if not owner.numbers:
        raise ChannelError("set owner.numbers (the owner's own numbers) in .state/rcs.toml first")
    shown = engine.run_json(["chats", "show", "--limit", "1", "--", conversation_id])
    if not isinstance(shown, dict):
        raise EngineError(EngineErrorKind.BAD_OUTPUT)
    check_is_self_chat(parse_conversation(shown.get("conversation")), owner.numbers)
    with state_lock(paths.lock):
        write_json_atomic(paths.owner, {_KEY: conversation_id, "set_at": now.isoformat()})


def check_is_self_chat(conversation: Conversation, own_numbers: tuple[str, ...]) -> None:
    """Refuse a group, or a conversation with any number that isn't one of the owner's.

    A member with no number can't be checked, so it's refused too (fail closed).

    Raises:
        ChannelError: It isn't a self-chat.
    """
    if conversation.is_group:
        raise ChannelError("the owner channel can't be a group chat")
    own = {_NON_DIGITS.sub("", number) for number in own_numbers}
    members = [_NON_DIGITS.sub("", p.number) for p in conversation.participants]
    if not members or any(member not in own for member in members):
        raise ChannelError("the owner channel must have no one in it but the owner's own numbers")
