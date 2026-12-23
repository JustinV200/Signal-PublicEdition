"""Per-room settings: `<state_dir>/rooms/<room id>/settings.json` (spec 9's per-room fields).

Linked repos and sharing rules are the code feature's own file, not this one. Anything invalid,
stored or submitted, raises StoreError. Only the daemon writes it.
"""

import json
import re
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from signal_rooms.owner_only import read_text, write_json_atomic
from signal_rooms.paths import room_state_dir
from signal_rooms.store.errors import StoreError
from signal_rooms.store.reset_notice import MAX_REV, ResetNotice
from signal_rooms.store.settings_checks import SHA256_PATTERN, check_picks, check_skills

SETTINGS_FILE_NAME = "settings.json"
SETTINGS_VERSION = 1
FILE_SHARING_CHOICES = ("on", "off", "ask")
MAX_EMAIL_CHARS = 254
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+$")
_UPDATE_LOCK = threading.Lock()
# Keys a settings file written by an older version may lack.
_OPTIONAL_KEYS = {"contribute", "membership_stamp", "mode_stamp", "access_rev", "reset"}
# Keys an older version wrote: accepted in a stored file, ignored and never written again.
_RETIRED_KEYS = {"skills_admission"}
_KEYS = {
    "v",
    "member_relay",
    "tool_picks",
    "room_full_auto",
    "skill_auto_approve",
    "approved_skills",
    "sync_email",
    "file_sharing",
}


@dataclass(frozen=True)
class RoomSettings:
    """This install's settings for one room. Defaults are the safe choices (all off)."""

    member_relay: bool = False
    tool_picks: tuple[str, ...] = ()
    room_full_auto: bool = False
    skill_auto_approve: bool = False
    approved_skills: Mapping[str, str] = field(default_factory=dict)  # name -> sha256 hex
    sync_email: str | None = None
    file_sharing: str = "ask"
    # Whether this machine may run other members' asks; None: not chosen.
    contribute: bool | None = None
    # What we had agreed to when the permissions above were saved (choices/agreement.py).
    membership_stamp: str | None = None
    mode_stamp: str | None = None
    # Grows at every new agreement and reset, so a click from before one can be refused.
    access_rev: int = 0
    reset: ResetNotice | None = None  # what was switched off and not yet seen

    def to_json(self) -> dict[str, Any]:
        """The file's JSON shape (exact keys, with "v")."""
        return {
            "v": SETTINGS_VERSION,
            "member_relay": self.member_relay,
            "tool_picks": list(self.tool_picks),
            "room_full_auto": self.room_full_auto,
            "skill_auto_approve": self.skill_auto_approve,
            "approved_skills": dict(self.approved_skills),
            "sync_email": self.sync_email,
            "file_sharing": self.file_sharing,
            "contribute": self.contribute,
            "membership_stamp": self.membership_stamp,
            "mode_stamp": self.mode_stamp,
            "access_rev": self.access_rev,
            "reset": None if self.reset is None else self.reset.to_json(),
        }

    @classmethod
    def from_json(cls, data: Any) -> "RoomSettings":
        """Parse and validate the file's JSON.

        Raises:
            StoreError: Wrong shape, unknown or missing key, or any invalid value.
        """
        if (
            not isinstance(data, dict)
            or set(data) - _OPTIONAL_KEYS - _RETIRED_KEYS != _KEYS
            or not _is_version(data["v"])
        ):
            raise StoreError("room settings have the wrong shape or version")
        picks = data["tool_picks"]
        if not isinstance(picks, list):
            raise StoreError("tool_picks must be a list")
        settings = cls(
            member_relay=data["member_relay"],
            tool_picks=tuple(picks),
            room_full_auto=data["room_full_auto"],
            skill_auto_approve=data["skill_auto_approve"],
            approved_skills=data["approved_skills"],
            sync_email=data["sync_email"],
            file_sharing=data["file_sharing"],
            contribute=data.get("contribute"),
            membership_stamp=data.get("membership_stamp"),
            mode_stamp=data.get("mode_stamp"),
            access_rev=data.get("access_rev", 0),
            reset=None if data.get("reset") is None else ResetNotice.from_json(data["reset"]),
        )
        _validate(settings)
        return settings


def load_room_settings(state_dir: Path, room_id: str) -> RoomSettings:
    """The room's settings; the defaults when there is no file.

    Raises:
        StoreError: The file exists but is unreadable or invalid.
    """
    path = room_state_dir(state_dir, room_id) / SETTINGS_FILE_NAME
    try:
        data = json.loads(read_text(path))
    except FileNotFoundError:
        return RoomSettings()
    except (OSError, ValueError) as error:
        raise StoreError(f"can't read {SETTINGS_FILE_NAME}: {error}") from error
    return RoomSettings.from_json(data)


def save_room_settings(state_dir: Path, room_id: str, settings: RoomSettings) -> None:
    """Validate, then write the room's settings (owner-only, atomic).

    Raises:
        StoreError: Any value is invalid (nothing is written).
    """
    _validate(settings)
    path = room_state_dir(state_dir, room_id) / SETTINGS_FILE_NAME
    write_json_atomic(path, settings.to_json())


def update_room_settings(
    state_dir: Path, room_id: str, change: Callable[[RoomSettings], RoomSettings]
) -> RoomSettings:
    """Load, apply `change` and save under one lock, so two writers can't drop each other's.

    Returns the saved settings.

    Raises:
        StoreError: the file is bad or the changed settings are invalid (nothing is written).
    """
    with _UPDATE_LOCK:
        settings = change(load_room_settings(state_dir, room_id))
        save_room_settings(state_dir, room_id, settings)
    return settings


def _validate(settings: RoomSettings) -> None:
    """Raise StoreError unless every field has the right type and shape."""
    flags = (settings.member_relay, settings.room_full_auto, settings.skill_auto_approve)
    if not all(isinstance(flag, bool) for flag in flags):
        raise StoreError("member_relay, room_full_auto and skill_auto_approve must be true/false")
    if settings.contribute is not None and not isinstance(settings.contribute, bool):
        raise StoreError("contribute must be true, false or unset")
    check_picks(settings.tool_picks)
    check_skills(settings.approved_skills)
    _check_reset_fields(settings)
    email = settings.sync_email
    if email is not None and not (
        isinstance(email, str) and len(email) <= MAX_EMAIL_CHARS and EMAIL_PATTERN.fullmatch(email)
    ):
        raise StoreError("sync_email isn't a valid email address")
    if settings.file_sharing not in FILE_SHARING_CHOICES:
        raise StoreError(f"file_sharing must be one of {', '.join(FILE_SHARING_CHOICES)}")


def _is_version(value: Any) -> bool:
    """True for the int 1 only (JSON `true` equals 1 in Python, so check the type)."""
    return type(value) is int and value == SETTINGS_VERSION


def _check_reset_fields(settings: RoomSettings) -> None:
    """Raise StoreError unless the stamps, the rev and the notice have their shapes."""
    for stamp in (settings.membership_stamp, settings.mode_stamp):
        if stamp is not None and not (isinstance(stamp, str) and SHA256_PATTERN.fullmatch(stamp)):
            raise StoreError("membership_stamp and mode_stamp must be sha256 hex hashes")
    if type(settings.access_rev) is not int or not 0 <= settings.access_rev <= MAX_REV:
        raise StoreError("access_rev must be a whole number")
    if settings.reset is None:
        return
    if not isinstance(settings.reset, ResetNotice):
        raise StoreError("reset must be a reset notice")
    ResetNotice.from_json(settings.reset.to_json())  # refuse one the file couldn't be read with
