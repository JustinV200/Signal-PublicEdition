"""ResetNotice: which permissions of a room were switched off and not yet seen by the person.

Part of store/: it is one field of a room's settings file. `choices/` writes and words it.
"""

from dataclasses import dataclass
from typing import Any

from signal_rooms.store.errors import StoreError

MAX_REV = 2**53 - 1  # the largest integer a JSON reader in JavaScript keeps exactly
WHYS = ("membership", "mode")
DROPPABLE = (
    "member_relay",
    "contribute",
    "tool_picks",
    "room_full_auto",
    "skill_auto_approve",
    "approved_skills",
    "file_sharing",
    "linked_repos",
)


@dataclass(frozen=True)
class ResetNotice:
    """One notice. `id` is the access_rev of the newest reset in it; `why` is one of WHYS;
    `dropped` holds names from DROPPABLE, in that order, unique and never empty.
    """

    id: int
    why: str
    dropped: tuple[str, ...]

    def to_json(self) -> dict[str, Any]:
        """The JSON shape kept in the settings file."""
        return {"id": self.id, "why": self.why, "dropped": list(self.dropped)}

    @classmethod
    def from_json(cls, data: Any) -> "ResetNotice":
        """Parse and validate.

        Raises:
            StoreError: wrong shape, unknown or missing key, or any invalid value.
        """
        if not isinstance(data, dict) or set(data) != {"id", "why", "dropped"}:
            raise StoreError("reset notice has the wrong shape")
        notice_id, why, dropped = data["id"], data["why"], data["dropped"]
        if type(notice_id) is not int or not 0 <= notice_id <= MAX_REV:
            raise StoreError("reset notice id must be a whole number")
        if why not in WHYS:
            raise StoreError(f"reset notice why must be one of {', '.join(WHYS)}")
        # Comparing with DROPPABLE filtered by it covers unknown, repeated and out-of-order names.
        if (
            not isinstance(dropped, list)
            or not dropped
            or dropped != [name for name in DROPPABLE if name in dropped]
        ):
            raise StoreError("reset notice dropped names are wrong")
        return cls(notice_id, why, tuple(dropped))
