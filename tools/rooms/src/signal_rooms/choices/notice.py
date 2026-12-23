"""The words that tell a person which choices were switched off, and marking them as seen.

Part of choices/. The console shows these through `/choices/notice`.
"""

from dataclasses import replace
from pathlib import Path

from signal_rooms.choices.agreement import OUT, Agreement
from signal_rooms.choices.service import read_choices
from signal_rooms.store import RoomSettings, update_room_settings

_LEADS = {
    # Also true for a settings file from before the stamps, which is reset once.
    "membership": "Your choices for this room were reset because you left it, were out of it, "
    "or Signal was updated. Off again:",
    "mode": "Your place or mode in this room changed since you chose these, so they are off again:",
}
_LABELS = {
    "member_relay": "relaying for members",
    "contribute": "running other members' asks",
    "tool_picks": "the tools you allowed",
    "room_full_auto": "full auto",
    "skill_auto_approve": "approving skills automatically",
    "approved_skills": "the skills you approved",
    "file_sharing": "sharing files without asking",
    "linked_repos": "sharing code from your linked repos",
}


def read_notice(state_dir: Path, room_id: str, agreement: Agreement | None) -> dict | None:
    """`{id, why, dropped, text}` for what was switched off and not chosen again, or None.

    Raises:
        StoreError: the settings file is unreadable or invalid.
    """
    settings = read_choices(state_dir, room_id, agreement)
    notice = settings.reset
    if agreement is None or agreement == OUT or notice is None:
        return None
    dropped = [name for name in notice.dropped if not _chosen_again(settings, name)]
    if not dropped:
        return None
    labels = ", ".join(_LABELS[name] for name in dropped)
    text = f"{_LEADS[notice.why]} {labels}. Choose them again if you still want them."
    return {"id": notice.id, "why": notice.why, "dropped": dropped, "text": text}


def mark_seen(state_dir: Path, room_id: str, notice_id: int) -> None:
    """Clear the notice, only if it is still the one with `notice_id`.

    Raises:
        StoreError: the settings file is unreadable or invalid.
    """

    def clear(settings: RoomSettings) -> RoomSettings:
        if settings.reset is None or settings.reset.id != notice_id:
            return settings
        return replace(settings, reset=None)

    update_room_settings(state_dir, room_id, clear)


def _chosen_again(settings: RoomSettings, name: str) -> bool:
    """Whether the person has turned `name` on again since the reset."""
    if name == "linked_repos":  # not in this file, so the notice always keeps it
        return False
    value = getattr(settings, name)
    if name == "contribute":
        return value is True
    if name == "file_sharing":
        return value == "on"
    return value != getattr(RoomSettings(), name)
