"""The room facts the report depends on: may we send, to whom, in which membership, and what
tools the room can use.

Part of membership/report.
"""

import hashlib
import logging
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary

from signal_rooms.choices import agreed, read_choices
from signal_rooms.content import LogView
from signal_rooms.membership.report.build import RoomSharing
from signal_rooms.store import StoreError
from signal_rooms.sync import OpenRoom, Peer, PeerKind

log = logging.getLogger(__name__)

# Only a cache: a room's view is replaced whenever its log changes, so a scan can't go stale.
_ENDINGS: WeakKeyDictionary[LogView, dict[str, list[str]]] = WeakKeyDictionary()


def may_send(room: OpenRoom) -> bool:
    """The gate: our join is complete (the index says member) and content flows."""
    return room.index_status == "member" and room.content_open()


def still_member(room: OpenRoom, peer: Peer) -> bool:
    """Whether `peer` is a member now: a send can block, and someone be kicked meanwhile."""
    with room.lock:
        now = room.peers.get(peer.node)
    return now is not None and now.kind is PeerKind.MEMBER and now.key == peer.key


def membership_of(room: OpenRoom, *keys: str) -> str:
    """Names the current memberships of `keys` in the room: a hash over the entries that ended
    their earlier ones.

    An entry ends a membership if it is that key's own stored leave (only they can sign it), or a
    kick of it that the rules placed; a refused kick changes nothing. The name is the same from
    pending through member and new after each rejoin. A re-ordered log can un-place a kick and
    bring an old name back, so whoever finds something under another name deletes it for good.
    """
    with room.lock:
        endings = _ENDINGS.get(room.view)
        if endings is None:
            endings = _ENDINGS[room.view] = _find_endings(room)
        hashes = sorted(h for key in keys for h in endings.get(key, ()))
    return hashlib.sha256("".join(hashes).encode()).hexdigest()


def _find_endings(room: OpenRoom) -> dict[str, list[str]]:
    """Key -> the hashes of the entries that ended a membership of that key."""
    found: dict[str, list[str]] = {}
    for entry_hash in room.log.hashes():
        record = room.log.get(entry_hash)
        if record is None:
            continue
        if record.body["op"] == "leave":
            found.setdefault(record.author, []).append(entry_hash)
        elif record.body["op"] == "kick" and room.view.is_placed(entry_hash):
            found.setdefault(record.body["member"], []).append(entry_hash)
    return found


def room_sharing(state_dir: Path, engine: Any, room: OpenRoom) -> RoomSharing:
    """Our mode and tool settings there; damaged settings show no tool as shared."""
    try:
        with agreed(engine, room.room_id) as agreement:
            settings = read_choices(state_dir, room.room_id, agreement)
    except StoreError as error:
        log.warning("report: showing no tool as shared: %s", error)
        return RoomSharing(None)
    return RoomSharing(room.own_mode(), settings.tool_picks, settings.room_full_auto)
