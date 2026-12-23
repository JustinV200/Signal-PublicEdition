"""Which room mode an item type needs, checked against a replayed room state.

Part of content/. The judge asks this at the log head an item carries and again at the current
head (spec 7.7 "Signed content"); the mode math itself lives in log/rules.
"""

from collections.abc import Mapping

from signal_rooms.log.rules import RoomState, effective_mode, is_member, mode_allows

# The lowest mode of the author that allows each item type.
TYPE_MIN_MODE: Mapping[str, str] = {
    "chat": "chat_only",
    "receipt_batch": "chat_only",
    "agent": "read_only_agent",
    "compact": "read_only_agent",
    "intent": "secure",
    "file_version": "files",  # not a level: see mode_allows
    "share": "full_trust",
}

# TODO: U22 decides whether managing shared files (can_manage_shared_files) also gates
# file_version and share items; today only the author's mode does.


def type_problem(state: RoomState, author: str, item_type: str, current: bool) -> str | None:
    """Why `author` may not post `item_type` in `state`, or None when it may.

    Args:
        state: The room state at the item's carried head, or the current head.
        author: The item's author key.
        item_type: One of `TYPE_MIN_MODE`.
        current: True for the current head, where a departed author is judged by the room mode
            (their older items stay valid if the room still allows the type).
    """
    if is_member(state, author):
        mode = effective_mode(state, author)
    elif current:
        mode = state.mode
    else:
        return "author isn't a member at the item's head"
    assert mode is not None
    needed = TYPE_MIN_MODE[item_type]
    if not mode_allows(mode, needed):
        where = "now" if current else "at the item's head"
        return f"{item_type} needs {needed} mode, author is at {mode} {where}"
    return None
