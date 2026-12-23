"""Create a room: its folder, its first log entry, its index row and its recovery code.

Part of membership/join/host. The create entry is signed with our identity key (a human action,
so the route that calls this is console-only). The recovery code is returned to the caller and
sealed on disk until they say they saved it; only its public commit goes in the log.
"""

from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

from signal_rooms.identity import ProfileError, validate_name
from signal_rooms.log import LOG_KIND, EntryHeader, LogStore, LogStoreError, make_entry_body
from signal_rooms.log.recovery import new_recovery
from signal_rooms.log.rules import MODE_LEVELS
from signal_rooms.membership.join.deps import JoinDeps, JoinError, own_name
from signal_rooms.membership.recovery_file import seal_code
from signal_rooms.secrets import SecretStoreError
from signal_rooms.signing import RecordError, sign_record, verify_record
from signal_rooms.store import RoomEntry, StoreError, add_room, taken_folder_names, unique_folder


@dataclass(frozen=True)
class CreatedRoom:
    """The new room; `recovery_code` is shown to the person and is not in the repr.
    `recovery_key` is its public key: `forget_code` takes it once they saved the code."""

    room: str
    name: str
    folder: str
    mode: str
    recovery_code: str = field(repr=False)
    recovery_key: str


def store_room(state_dir: Path, create: dict, entry: RoomEntry) -> None:
    """Write a new room's signed create record into its folder and list it in the index.

    Raises:
        LogStoreError, StoreError, OSError: it couldn't be written.
    """
    logs = Path(entry.folder) / "log"
    LogStore(logs, entry.room_id, partial(verify_record, kind=LOG_KIND)).add(create)
    add_room(state_dir, entry)


def create_room(deps: JoinDeps, name: str, mode: str) -> CreatedRoom:
    """Make a room with us as owner.

    Raises:
        JoinError: the name or mode is bad, or the room couldn't be written (in words).
    """
    try:
        name = validate_name(name, "Room name")
    except ProfileError as error:
        raise JoinError(str(error)) from error
    if mode not in MODE_LEVELS:
        raise JoinError(f"The mode must be one of {', '.join(MODE_LEVELS)}.")
    recovery = new_recovery()
    now = int(deps.clock())
    fields = {
        "name": name,
        "mode": mode,
        "recovery_key": recovery.commit,
        "endpoint": deps.engine.own_node,
        "owner_name": own_name(deps),
    }
    try:
        record = sign_record(
            deps.identity.identity_key,
            LOG_KIND,
            make_entry_body("create", EntryHeader(None, None, 1, now), fields),
        )
        taken = taken_folder_names(deps.state_dir)
        folder = unique_folder(deps.rooms_home, name, taken)
        entry = RoomEntry(record.hash, name, str(folder), "member", now)
        sealed = seal_code(deps.state_dir, record.hash, recovery)  # before the entry is stored
        try:
            store_room(deps.state_dir, record.to_json(), entry)
        except LogStoreError:
            sealed.unlink(missing_ok=True)  # nothing was stored, so the code means nothing
            raise
    except (RecordError, LogStoreError, StoreError, OSError, ValueError, SecretStoreError) as error:
        raise JoinError(f"Couldn't create the room: {error}") from error
    deps.engine.rooms.reload()
    return CreatedRoom(
        record.hash, name, str(folder), mode, recovery.code, recovery.commit["public_key"]
    )
