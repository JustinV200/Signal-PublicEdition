"""The new owner's recovery code: made and committed automatically, shown until they saved it.

Part of membership/admin. After a transfer or a step-down the new owner must commit a fresh
recovery key before anything else (spec 7.7). Every new code is sealed on disk first
(membership/recovery_file.py); `waiting_code` shows the current one until `forget_code`.
"""

import logging
from pathlib import Path
from weakref import WeakKeyDictionary

from signal_rooms.log.recovery import new_recovery
from signal_rooms.log.rules import is_owner
from signal_rooms.membership.admin.deps import AdminDeps, AdminError, sign
from signal_rooms.membership.recovery_file import code_path, seal_code, unseal_code
from signal_rooms.secrets import SecretStoreError
from signal_rooms.sync import ROOM_NOT_READY, OpenRoom

log = logging.getLogger(__name__)

# room -> how many log entries it held when its log last refused our commit. The admin worker asks
# every few seconds; the same log gives the same answer, and each answer costs several replays.
_REFUSED_AT: WeakKeyDictionary[OpenRoom, int] = WeakKeyDictionary()


def _current_code(deps: AdminDeps, room_id: str) -> tuple[Path, str] | None:
    """(file, key) of the sealed code of the room's current recovery key, if it is still here. None
    while a commit is still to come (that one brings another code), or if the room isn't open."""
    room = deps.engine.rooms.get(room_id)
    if room is None:
        return None
    with room.lock:
        state = room.view.current()
    if state.recovery_pending or state.recovery_key is None:
        return None
    key = state.recovery_key["public_key"]
    path = code_path(deps.state_dir, room_id, key)
    return (path, key) if path.is_file() else None


def code_waiting(deps: AdminDeps, room_id: str) -> bool:
    """Whether a sealed recovery code is waiting to be shown (the admin view says so)."""
    return _current_code(deps, room_id) is not None


def commit_if_new_owner(deps: AdminDeps, room: OpenRoom) -> bool:
    """Commit a fresh recovery key if we are the owner and one is pending; True if we did.

    The sealed code is written before the commit is signed, so a crash never loses a committed
    key's code; it is deleted again only if the commit is refused. After a refusal this does nothing
    until the log holds a new entry.

    Raises:
        AdminError: the room's log would drop the commit.
    """
    own = deps.identity.identity_public_key
    with room.lock:
        state = room.view.current()
        if not (state.recovery_pending and is_owner(state, own)):
            return False
        entries = len(room.log.hashes())
        if _REFUSED_AT.get(room) == entries:
            return False
        fresh = new_recovery()
        path = seal_code(deps.state_dir, room.room_id, fresh)
        try:
            sign(
                deps,
                room.room_id,
                "recovery_commit",
                {"recovery_key": fresh.commit},
                parent=state.owner_epoch,
            )
        except AdminError:  # after any other error the commit may be stored: keep its only code
            if len(room.log.hashes()) == entries:
                path.unlink(missing_ok=True)  # nothing was committed, so the code means nothing
                _REFUSED_AT[room] = entries
            raise
        return True


def waiting_code(deps: AdminDeps, room_id: str) -> dict:
    """`{"code", "key"}` of the room's current recovery key while it is sealed here, else both
    None. Nothing is deleted. A former owner's file is for an old key, so it never matches.

    Raises:
        AdminError: the room isn't open here, so we can't tell (or its folder is missing), or the
            sealed code can't be opened.
    """
    if deps.engine.rooms.get(room_id) is None:
        raise AdminError(deps.engine.rooms.folder_missing(room_id) or ROOM_NOT_READY)
    found = _current_code(deps, room_id)
    if found is None:
        return {"code": None, "key": None}
    path, key = found
    try:
        code = unseal_code(path)
    except (OSError, ValueError, KeyError, SecretStoreError) as error:
        # Keep the file: it is the owner's only copy of the code.
        # Only the kind of a decoding error: its text can hold the code's bytes.
        reason = error if isinstance(error, OSError) else type(error).__name__
        log.warning("couldn't open the recovery code of room %s: %s", room_id[:12], reason)
        raise AdminError("Couldn't open the saved recovery code. It is kept; try again.") from error
    return {"code": code, "key": key}


def forget_code(deps: AdminDeps, room_id: str, key: str) -> dict:
    """The person saved the code of `key` (hex): delete its file. Repeating it is fine."""
    code_path(deps.state_dir, room_id, key).unlink(missing_ok=True)
    return {}
