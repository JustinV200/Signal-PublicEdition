"""Reading and changing a room's choices under the current agreement.

Part of choices/. The first read or change under a new agreement saves the reset, so nothing that
ended can come back. Callers get the agreement from `agreed` and stay inside its block.

Turning something off needs no agreement: use `store.update_room_settings`, which leaves the
stamps alone.
"""

import logging
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from signal_rooms.choices.agreement import OUT, Agreement
from signal_rooms.choices.in_force import in_force
from signal_rooms.store import (
    DROPPABLE,
    ResetNotice,
    RoomSettings,
    StoreError,
    load_room_settings,
    update_room_settings,
)
from signal_rooms.sync import ROOM_NOT_READY

log = logging.getLogger(__name__)

NOT_A_MEMBER = "You aren't a member of that room."


class ChoiceRefused(ValueError):  # noqa: N818 (names the outcome)
    """A choice can't be saved now; str() says why, for the person."""


def next_rev(old: int) -> int:
    """A rev above `old` that doesn't repeat one from a lost file (the time in ms)."""
    return max(old + 1, int(time.time() * 1000))


def check_agreed(agreement: Agreement | None) -> None:
    """Raise ChoiceRefused unless we are in the room."""
    if agreement is None:
        raise ChoiceRefused(ROOM_NOT_READY)
    if agreement == OUT:
        raise ChoiceRefused(NOT_A_MEMBER)


def read_choices(state_dir: Path, room_id: str, agreement: Agreement | None) -> RoomSettings:
    """The room's settings as they count now, saving any reset that is due.

    Raises:
        StoreError: the settings file is unreadable or invalid.
    """
    settings = load_room_settings(state_dir, room_id)
    if agreement is None:  # can't tell yet: permissions read as off, nothing is written
        return in_force(settings, None)
    settled = _settled(settings, agreement)
    if settled is settings:
        return in_force(settings, agreement)
    try:
        # Turning something off takes no room lock, so only save over what was judged.
        saved = update_room_settings(state_dir, room_id, lambda s: settled if s == settings else s)
    except (StoreError, OSError) as error:
        log.warning("choices: couldn't save a reset, trying again next read: %s", error)
        return in_force(settled, agreement)
    return in_force(saved, agreement)


def change_choices(
    state_dir: Path,
    room_id: str,
    agreement: Agreement | None,
    change: Callable[[RoomSettings], RoomSettings],
) -> RoomSettings:
    """Apply `change` to the settled settings and save them under `agreement`.

    It doesn't raise the rev by itself; a caller that needs that does it in `change`.

    Raises:
        ChoiceRefused: we aren't in the room, or can't tell yet.
        StoreError: the file is bad or the changed settings are invalid.
    """
    check_agreed(agreement)
    return update_room_settings(state_dir, room_id, lambda s: change(_settled(s, agreement)))


def note_dropped(state_dir: Path, room_id: str, agreement: Agreement, name: str) -> None:
    """Add `name` (from DROPPABLE) to the notice, for a permission kept outside the settings.

    A failed save is logged, not raised: only the notice is lost.
    """

    def note(settings: RoomSettings) -> RoomSettings:
        base = _settled(settings, agreement)
        rev = next_rev(base.access_rev)
        return replace(base, access_rev=rev, reset=_with_dropped(base.reset, [name], "mode", rev))

    try:
        update_room_settings(state_dir, room_id, note)
    except (StoreError, OSError) as error:
        log.warning("choices: couldn't note what was switched off: %s", error)


def _settled(settings: RoomSettings, agreement: Agreement) -> RoomSettings:
    """`settings` itself if saved under `agreement`; else the reset version, newly stamped.

    Also stamps a room on its first read as a member, so a click from an earlier membership
    can't match its rev.
    """
    if (settings.membership_stamp, settings.mode_stamp) == agreement:
        return settings
    allowed = in_force(settings, agreement)
    dropped = [
        name
        for name in DROPPABLE
        # linked_repos is no setting of this file (code/repos resets those, see note_dropped).
        if name != "linked_repos" and getattr(allowed, name) != getattr(settings, name)
    ]
    why = "membership" if settings.membership_stamp != agreement.membership else "mode"
    rev = next_rev(settings.access_rev)
    return replace(
        allowed,
        membership_stamp=agreement.membership,
        mode_stamp=agreement.mode,
        access_rev=rev,
        reset=_with_dropped(settings.reset, dropped, why, rev),
    )


def _with_dropped(
    old: ResetNotice | None, dropped: list[str], why: str, rev: int
) -> ResetNotice | None:
    """The notice after dropping `dropped`: merged with `old`; `old` if nothing dropped."""
    if not dropped:
        return old
    if old is not None:
        dropped = [*dropped, *old.dropped]
        why = "membership" if "membership" in (why, old.why) else why
    return ResetNotice(rev, why, tuple(n for n in DROPPABLE if n in dropped))
