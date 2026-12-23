"""Which saved permissions count under an agreement. Pure.

Part of choices/. A permission ends with what it was agreed to; a refusal stays.
"""

from dataclasses import replace

from signal_rooms.choices.agreement import OUT, Agreement
from signal_rooms.store import RoomSettings

# Higher is stricter. A reset keeps a stored choice that is stricter than the default.
_STRICTNESS = {"on": 0, "ask": 1, "off": 2}


def in_force(settings: RoomSettings, agreement: Agreement | None) -> RoomSettings:
    """`settings` with only the permissions that count under `agreement`. None counts as OUT."""
    now = agreement or OUT
    # A None stamp never matches: not an OUT agreement, not a file from before the stamps.
    if now.membership is None or settings.membership_stamp != now.membership:
        settings = replace(
            settings,
            member_relay=False,
            # False, not None: None can be read as yes by who decides for the unchosen.
            contribute=False if settings.contribute else settings.contribute,
        )
    if now.mode is None or settings.mode_stamp != now.mode:
        settings = replace(
            settings,
            tool_picks=(),
            room_full_auto=False,
            skill_auto_approve=False,
            approved_skills={},
            file_sharing=max(
                settings.file_sharing, RoomSettings().file_sharing, key=_STRICTNESS.__getitem__
            ),
        )
    return settings
