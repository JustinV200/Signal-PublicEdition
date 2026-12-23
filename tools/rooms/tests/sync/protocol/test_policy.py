"""The receiver's frame policy table and the drop policy table (D126), as pure functions."""

from types import SimpleNamespace

import pytest

from signal_rooms.content import TYPE_MIN_MODE
from signal_rooms.sync.drops import for_requester
from signal_rooms.sync.peers import PeerKind
from signal_rooms.sync.protocol import (
    MEMBERS_ONLY,
    SYNC_KINDS_LOG,
    Registration,
    Sender,
    refusal,
)

LOG = Registration(lambda r, s: {}, SYNC_KINDS_LOG, content=False)  # heads, want_entries, notify
ITEMS = Registration(lambda r, s: {}, MEMBERS_ONLY, content=True)  # want_items
SECURE_ONLY = Registration(lambda r, s: {}, MEMBERS_ONLY, content=True, min_mode="secure")


def room(live: bool = True, ours: str | None = "full_trust", theirs: str | None = "full_trust"):
    """A stand-in room: whether content flows, our mode and the sender's mode."""
    return SimpleNamespace(
        content_open=lambda: live, own_mode=lambda: ours, mode_of=lambda key: theirs
    )


def sender(kind: PeerKind, the_room=None) -> Sender:
    """A sender of `kind` in a room (None: a room id we don't know)."""
    return Sender("n" * 64, "k" * 64, kind, the_room, "ab" * 32)


@pytest.mark.parametrize(
    ("what", "registration", "who", "refused"),
    [
        ("member heads", LOG, sender(PeerKind.MEMBER, room()), None),
        ("stranger heads", LOG, sender(PeerKind.NONE, room()), "not a member"),
        ("paired heads", LOG, sender(PeerKind.PAIRED, room()), None),
        ("paired want_items", ITEMS, sender(PeerKind.PAIRED, room()), "not a member"),
        ("pending want_items", ITEMS, sender(PeerKind.PENDING, room()), "not a member"),
        ("kicked want_entries", LOG, sender(PeerKind.KICKED, room()), None),
        ("kicked want_items", ITEMS, sender(PeerKind.KICKED, room()), "not a member"),
        ("member want_items", ITEMS, sender(PeerKind.MEMBER, room()), None),
        (
            "ended room or we are kicked",
            ITEMS,
            sender(PeerKind.MEMBER, room(live=False)),
            "no content",
        ),
        ("unregistered type", None, sender(PeerKind.MEMBER, room()), "not supported"),
        ("unknown room", LOG, sender(PeerKind.MEMBER, None), "unknown room"),
        (
            "their mode too low",
            SECURE_ONLY,
            sender(PeerKind.MEMBER, room(theirs="chat_only")),
            "mode",
        ),
        ("our mode too low", SECURE_ONLY, sender(PeerKind.MEMBER, room(ours="chat_only")), "mode"),
        ("both modes high enough", SECURE_ONLY, sender(PeerKind.MEMBER, room()), None),
    ],
)
def test_frame_policy_table(what, registration, who, refused):
    reason = refusal(registration, who)
    assert (reason is None) if refused is None else (reason is not None and refused in reason), what


# type -> what chat_only, read_only_agent, secure, full_trust get: True is the full item
DROP_TABLE = {
    "chat": (True, True, True, True),
    "receipt_batch": (True, True, True, True),
    "agent": (False, True, True, True),
    "compact": (False, True, True, True),
    "intent": (False, False, True, True),
    "file_version": (False, False, False, True),
    "share": (False, False, False, True),
}
MODES = ("chat_only", "read_only_agent", "secure", "full_trust")


@pytest.mark.parametrize("item_type", sorted(DROP_TABLE))
def test_drop_policy_table(item_type):
    assert set(DROP_TABLE) == set(TYPE_MIN_MODE)
    bundle = {"record": {"body": {"type": item_type}}, "fields": {"x": 1}}
    for mode, full in zip(MODES, DROP_TABLE[item_type], strict=True):
        assert (for_requester(bundle, mode) is bundle) is full, mode
    stub = for_requester(bundle, None)  # not a member: nothing above a stub
    assert stub == {"record": bundle["record"]}
