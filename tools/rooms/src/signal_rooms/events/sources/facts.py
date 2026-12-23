"""RoomFacts: one room's snapshot, as the sources read it.

Part of events/sources. The log state is taken under the room's lock, which is released before
any git, sqlite or subprocess work.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import cache

from signal_rooms.chat import Thread
from signal_rooms.chat.mentions import mentions_me
from signal_rooms.code.conflicts import ConflictWarning
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.events.model import RoomNames, RoomRow
from signal_rooms.events.names import lookup_names, name_of
from signal_rooms.events.sources.activity import activity_lookup
from signal_rooms.events.sources.intent_index import IntentIndex
from signal_rooms.log import VerifiedRecord
from signal_rooms.log.rules import RoomState
from signal_rooms.signing import SignedRecord
from signal_rooms.sync import OpenRoom


@dataclass
class RoomMemory:
    """What the sources keep about a room between passes (lost on a restart, then rebuilt)."""

    intents: IntentIndex = field(default_factory=IntentIndex)
    refused_versions: set[str] = field(default_factory=set)  # unreadable items already logged


@dataclass(frozen=True)
class Known:
    """What we already know about a room when a pass starts; `last` is None on the first pass."""

    last: RoomRow | None
    active_conflicts: Mapping[tuple[str, str], tuple[str, ...]]
    memory: RoomMemory


@dataclass(frozen=True)
class RoomFacts:
    """Everything a source needs; `last` is None on the room's first pass."""

    room_id: str
    own_key: str
    state: RoomState
    head: str
    names: RoomNames
    entry_of: Callable[[str], VerifiedRecord | None]
    thread: Callable[[str], Thread]
    mentions_me: Callable[[tuple[str, ...]], bool]
    accepted: Callable[[str], list[tuple[SignedRecord, dict]]]
    warnings: Mapping[str, tuple[ConflictWarning, ...]]  # by repo id; only checked repos
    active_conflicts: Mapping[tuple[str, str], tuple[str, ...]]
    memory: RoomMemory
    last: RoomRow | None
    now: int
    last_activity: Callable[[str, str], int | None]

    def name_of(self, key: str) -> str:
        """A member's display name."""
        return name_of(self.names, key)


def room_warnings(context: DaemonContext, room_id: str) -> dict[str, tuple[ConflictWarning, ...]]:
    """The WIP service's latest conflict warnings for the room, by repo id."""
    wip = context.components.get("wip")
    if wip is None:
        return {}
    return {repo: found for (room, repo), found in wip.warnings().items() if room == room_id}


def accepted_items(room: OpenRoom) -> set[str]:
    """The hashes of the items the room accepts now, held with their fields or not."""
    with room.lock:
        return {record.hash for record in room.items.accepted_records()}


def gather(context: DaemonContext, room: OpenRoom, known: Known, now: int) -> RoomFacts:
    """Snapshot the room. The caller has checked that its log has a create entry."""
    with room.lock:
        state, head = room.view.current(), room.view.head
    chat = context.components["chat"]
    content = context.components["room_content"]
    labels = chat.labels()
    own_key = context.identity.identity_public_key

    @cache  # each call sorts every item of the room
    def accepted(item_type: str) -> list[tuple[SignedRecord, dict]]:
        return content.accepted(room.room_id, item_type)

    return RoomFacts(
        room_id=room.room_id,
        own_key=own_key,
        state=state,
        head=head,
        names=lookup_names(room),
        entry_of=room.log.get,
        thread=lambda which: chat.thread(room.room_id, which),
        mentions_me=lambda mentions: mentions_me(mentions, labels),
        accepted=accepted,
        warnings=room_warnings(context, room.room_id),
        active_conflicts=known.active_conflicts,
        memory=known.memory,
        last=known.last,
        now=now,
        last_activity=activity_lookup(context.state_dir, room.room_id, state, own_key, accepted),
    )
