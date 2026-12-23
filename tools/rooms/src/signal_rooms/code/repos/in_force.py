"""The linked repos as they count now: sharing ends with the mode agreement it was chosen under.

Part of code/repos. Everything that may send code reads the links here, inside `choices.agreed`.
The first read under a new agreement saves `shared` as off, so it can't come back on.
"""

import logging
from pathlib import Path

from signal_rooms.choices import Agreement, note_dropped
from signal_rooms.code.repos.errors import RepoError
from signal_rooms.code.repos.links import (
    LinkedRepo,
    LinksFile,
    load_links_file,
    swap_links_file,
    unshared,
)

logger = logging.getLogger(__name__)


def links_in_force(state_dir: Path, room_id: str, agreement: Agreement | None) -> list[LinkedRepo]:
    """The room's linked repos, `shared` off unless chosen under `agreement`.

    With no agreement (the room can't be judged yet) they read as off and nothing is written.

    Raises:
        RepoError: the links file is unreadable or invalid.
    """
    file = load_links_file(state_dir, room_id)
    if not file.repos:
        return []
    if agreement is not None and agreement.mode is not None and agreement.mode == file.mode_stamp:
        return file.repos
    off = unshared(file.repos)
    if agreement is None:
        return off
    reset = LinksFile(off, agreement.mode)
    if file == reset:  # a room we've left isn't written again at every tick
        return off
    try:
        saved = swap_links_file(state_dir, room_id, file, reset)
    except (RepoError, OSError) as error:
        logger.warning("repos: couldn't save a reset, trying again next read: %s", error)
        return off
    # Outside the links lock: the notice is kept under the settings lock.
    if saved and any(repo.rules.shared for repo in file.repos):
        note_dropped(state_dir, room_id, agreement, "linked_repos")
    return off
