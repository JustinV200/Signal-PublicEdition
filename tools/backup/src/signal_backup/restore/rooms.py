"""The rooms rules (spec 7.20): which rooms files a restore may write, and where.

`tools/rooms/.state`, `~/Signal Rooms` and Linux's `rooms.key` are one unit. An identity must
never be active on two PCs, and a restored one that posts before it has caught up breaks
itself. So `--in-place` puts none of the unit back: that waits for the rooms update.

TODO: put the unit back in place, behind tools/rooms' restore hold.
"""

import re
from pathlib import Path

# Where the output of a restore goes, and on which PC: it decides what is dropped.
SAME_PC_FOLDER = "same-folder"
OTHER_PC_FOLDER = "other-folder"
IN_PLACE = "in-place"
NO_ROOMS = "no-rooms"  # in place on another PC, or after the identity moved

OTHER_PC_WORDS = (
    "This backup is from another PC, so rooms starts with a new identity here: an owner uses the "
    "recovery code, a manager is added again, others join again."
)
MOVED_WORDS = "Rooms was left out: your rooms identity moved to another PC."
NO_KEYS_WORDS = "The rooms keys were left out of this folder."
NOT_PUT_BACK_WORDS = (
    "Rooms data was restored to {folder}. Don't put it back yet: that needs the rooms update."
)
# Temp files left by an interrupted write hold the same keys.
_IDENTITY = re.compile(r"\.?identity(\.moved)?\.json(\..*)?")
_ROOMS_KEY = re.compile(r"\.?rooms\.key(\..*)?")
_STATE_DIR = "tools/rooms/.state/"
_HOLD_FILE = "restore-hold.json"


def is_dropped(policy: str, part_id: str, rel: str, source: str) -> bool:
    """Whether a restore leaves this file or folder out.

    Args:
        policy: One of the four above.
        rel: Its path within its part, with "/".
        source: Its whole path as the snapshot names it.
    """
    low = source.casefold() + "/"
    if "/tools/backup/.state/" in low:
        return True
    name = low.rstrip("/").rsplit("/", 1)[-1]
    in_state = f"/{_STATE_DIR}" in low
    is_key = bool(_ROOMS_KEY.fullmatch(name))
    is_identity = in_state and bool(_IDENTITY.fullmatch(name))
    if policy == SAME_PC_FOLDER:
        return is_key or is_identity
    if policy == OTHER_PC_FOLDER:
        return is_key or in_state
    if policy == NO_ROOMS:
        return is_key or in_state or part_id == "rooms-folders"
    return _is_dropped_in_place(part_id, rel.casefold(), name, is_key or is_identity)


def _is_dropped_in_place(part_id: str, rel: str, name: str, is_secret: bool) -> bool:
    """The copy `--in-place` extracts on the same PC: only the real identity and key."""
    if part_id == "signal" and rel.startswith(_STATE_DIR):
        return name == _HOLD_FILE or (is_secret and rel != f"{_STATE_DIR}identity.json")
    if part_id == "signal-keys" and rel == "rooms.key":
        return False
    return is_secret


def is_unit(part_id: str, rel: str) -> bool:
    """Whether a file is rooms data, which `--in-place` leaves in the extracted copy."""
    if part_id == "rooms-folders":
        return True
    if part_id == "signal-keys":
        return rel == "rooms.key"
    return part_id == "signal" and rel.casefold().startswith(_STATE_DIR)


def state_dir(repo_root: Path) -> Path:
    """tools/rooms/.state in the checkout."""
    return repo_root / "tools" / "rooms" / ".state"
