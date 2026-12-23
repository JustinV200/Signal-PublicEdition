"""The handover itself: rooms' identity changes its name, and back (plan section 4).

Every version of rooms finds no identity under another name, and losing the renamed file loses
the key with it.
"""

from signal_fleet.errors import FleetError, Refused, StillRunning
from signal_fleet.machine import proof
from signal_fleet.paths import FleetPaths, move_file, save_json

IDENTITY_FILE = "identity.json"
MOVED_FILE = "identity.moved.json"
HOLD_FILE = "restore-hold.json"


def has_identity(paths: FleetPaths) -> bool:
    """Whether rooms has an identity under its own name."""
    return (paths.rooms_state / IDENTITY_FILE).exists()


def identity_is_moved(paths: FleetPaths) -> bool:
    """Whether the handover's rename has happened."""
    return (paths.rooms_state / MOVED_FILE).exists() and not has_identity(paths)


def hand_over(paths: FleetPaths) -> None:
    """Rename identity.json to identity.moved.json, on disk when this returns.

    Raises:
        Refused: the rooms lock isn't held, or the files aren't as they must be.
        FleetError: the rename failed; the identity is still this PC's.
    """
    if not proof.is_held(proof.lock_path(paths, "rooms")):
        raise Refused("the rooms daemon's lock isn't held, so nothing was handed over")
    identity, moved = paths.rooms_state / IDENTITY_FILE, paths.rooms_state / MOVED_FILE
    if not identity.exists() or moved.exists():
        raise Refused(f"nothing was handed over: {identity} must be there and {moved} not")
    try:
        move_file(identity, moved)
    except OSError as error:
        raise FleetError(f"couldn't rename {identity}: {error.strerror}") from None
    if identity.exists():
        raise FleetError(f"{identity} is still there after the rename")


def take_back(paths: FleetPaths) -> None:
    """Hold the rooms until they've caught up, then give the identity its name back. Repeatable.

    Raises:
        StillRunning: the rooms daemon has its lock.
        Refused: both files are there, so which is current isn't known.
        FleetError: a file couldn't be written or renamed.
    """
    lock = proof.lock_path(paths, "rooms")
    held_before = proof.is_held(lock)
    if not proof.hold(lock):
        raise StillRunning("close the rooms daemon, then run this again")
    try:
        identity, moved = paths.rooms_state / IDENTITY_FILE, paths.rooms_state / MOVED_FILE
        if identity.exists() and moved.exists():
            raise Refused(f"both {identity} and {moved} are there; keep one, then run this again")
        # The hold first: the identity must never be usable without it.
        save_json(paths.rooms_state / HOLD_FILE, {"v": 1})
        if moved.exists():
            move_file(moved, identity)
    except OSError as error:
        raise FleetError(f"couldn't take the identity back: {error.strerror}") from None
    finally:
        if not held_before:
            proof.release(lock)
