"""Delete the WIP refs of members who can no longer share, in every clone linked to a room.

Part of code/bundle/transfer. A clone may be linked in several rooms, so a peer's ref stays if
any room that links the clone still allows that member. The round is skipped until every room
in the index is open, so a room that hasn't opened yet can't empty the allowed set. A room closed
for a missing folder isn't waited for; the clones it links are left alone.
"""

import logging
from pathlib import Path

from signal_rooms.code.bundle.repo import prune_peer_refs
from signal_rooms.code.bundle.transfer.peers import allowed_fingerprints
from signal_rooms.code.git import GitError
from signal_rooms.code.repos import LinkedRepo, RepoError, load_links
from signal_rooms.store import StoreError, load_rooms
from signal_rooms.sync import SyncEngine

logger = logging.getLogger(__name__)


def prune_round(engine: SyncEngine, state_dir: Path) -> None:
    """Delete peer refs nobody allows any more; one bad clone never stops the rest."""
    try:
        indexed = {entry.room_id for entry in load_rooms(state_dir)}
    except (OSError, StoreError) as error:
        logger.warning("wip: can't read the rooms index: %s", error)
        return
    rooms = engine.rooms.all()
    closed = indexed - {room.room_id for room in rooms}
    if any(engine.rooms.folder_missing(room_id) is None for room_id in closed):
        return
    clones: dict[Path, tuple[LinkedRepo, list[frozenset[str] | None]]] = {}
    # None for a closed room: we can't tell what it allows, so its clones keep every ref.
    judged = [(room.room_id, room) for room in rooms if room.content_open()]
    for room_id, room in judged + [(room_id, None) for room_id in closed]:
        try:
            repos = load_links(state_dir, room_id)
        except RepoError as error:
            logger.warning("wip: room %s: %s", room_id[:8], error)
            return  # can't tell what the room allows: prune nothing this round
        allowed = None if room is None else allowed_fingerprints(room)
        for repo in repos:
            clones.setdefault(Path(repo.path).resolve(), (repo, []))[1].append(allowed)
    for repo, allowed in clones.values():
        if any(entry is None for entry in allowed):
            continue
        union = frozenset().union(*(entry for entry in allowed if entry is not None))
        try:
            for name in prune_peer_refs(repo, union):
                logger.info("wip: removed %s from %s", name, repo.path)
        except GitError as error:
            logger.warning("wip: can't prune %s: %s", repo.path, error)
