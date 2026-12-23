"""The join record: where a joiner is in joining one room, kept in `<state>/rooms/<id>/join.json`.

Part of membership/join/joiner. It holds the join pass (ts + signature) the inviter's daemon
signed for us, who to pull from, and the people the joiner was shown, so a restart loses nothing.
Only the daemon writes it (owner-only, atomic). Stages: summary, requested, denied, refused,
confirm_again, joined, left, withdrawn (declined while the request was pending; backout.py settles
it). progress.py says how a stage moves; "syncing" is derived, not kept.
"""

import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from signal_rooms.membership.join.deps import JoinError
from signal_rooms.owner_only import read_text, write_json_atomic
from signal_rooms.paths import room_state_dir

FILE_NAME = "join.json"
VERSION = 1
STAGES = (
    "summary",
    "requested",
    "denied",
    "refused",
    "confirm_again",
    "joined",
    "left",
    "withdrawn",
)
VIAS = ("code", "invite")
_KEYS = {
    "v", "stage", "via", "ref", "inviter_node", "inviter_identity", "pass", "paired_at",
    "summary_members", "request", "requested_at", "earlier_status",
}  # fmt: skip


@dataclass(frozen=True)
class JoinRecord:
    """One room's join progress (see the module note for the stages)."""

    stage: str
    via: str
    ref: str  # the code_create or invite entry hash
    inviter_node: str
    inviter_identity: str
    pass_ts: int
    pass_sig: str
    paired_at: int
    summary_members: tuple[str, ...] = ()
    request: str | None = None
    requested_at: int | None = None
    earlier_status: str | None = None  # the index status a re-paired room had ("removed")

    def to_json(self) -> dict[str, Any]:
        """The file's JSON shape."""
        data = asdict(self)
        data["pass"] = {"ts": data.pop("pass_ts"), "sig": data.pop("pass_sig")}
        data["summary_members"] = list(self.summary_members)
        return {"v": VERSION, **data}

    @classmethod
    def from_json(cls, data: Any) -> "JoinRecord":
        """Parse the file's JSON; JoinError for any wrong shape or value."""
        try:
            if not isinstance(data, dict) or set(data) != _KEYS or data["v"] != VERSION:
                raise ValueError("wrong shape")
            if data["stage"] not in STAGES or data["via"] not in VIAS:
                raise ValueError("unknown stage or route")
            join_pass = data["pass"]
            members = data["summary_members"]
            if not isinstance(members, list) or not all(isinstance(k, str) for k in members):
                raise ValueError("bad summary_members")
            return cls(
                data["stage"], data["via"], data["ref"], data["inviter_node"],
                data["inviter_identity"], join_pass["ts"], join_pass["sig"], data["paired_at"],
                tuple(members), data["request"], data["requested_at"],
                data["earlier_status"],
            )  # fmt: skip
        except (ValueError, KeyError, TypeError) as error:
            raise JoinError(f"The join record is damaged: {error}") from error

    def with_(self, **changes: Any) -> "JoinRecord":
        """A copy with `changes` applied."""
        return replace(self, **changes)


def _path(state_dir: Path, room_id: str) -> Path:
    return room_state_dir(state_dir, room_id) / FILE_NAME


def has_record(state_dir: Path, room_id: str) -> bool:
    """Whether the room has a join record file. For pollers: `load_record` waits a while before
    it calls a file missing, and this doesn't."""
    return _path(state_dir, room_id).exists()


def load_record(state_dir: Path, room_id: str) -> JoinRecord | None:
    """The room's join record, or None when it has none (a room we created or fully joined).

    Raises:
        JoinError: the file is unreadable or damaged.
    """
    try:
        data = json.loads(read_text(_path(state_dir, room_id)))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        raise JoinError(f"Can't read the join record: {error}") from error
    return JoinRecord.from_json(data)


def save_record(state_dir: Path, room_id: str, record: JoinRecord) -> None:
    """Write the record (owner-only, atomic)."""
    write_json_atomic(_path(state_dir, room_id), record.to_json())


def delete_record(state_dir: Path, room_id: str) -> None:
    """Remove the record (nothing to do if there is none)."""
    _path(state_dir, room_id).unlink(missing_ok=True)
