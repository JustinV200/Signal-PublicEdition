"""This owner's choices for the room agent: tool picks, room full auto and contributing.

Part of agent/. Nothing else in the unit reads these settings. They count only under the
membership and agreement they were given under (choices/), so a late click is refused by its rev.
Turning something off needs no agreement and works in any room.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from signal_rooms.agent.rules import Access
from signal_rooms.choices import (
    ChoiceRefused,
    agreed,
    change_choices,
    next_rev,
    read_choices,
)
from signal_rooms.store import RoomSettings, get_room, update_room_settings
from signal_rooms.sync import ROOM_NOT_READY

CHANGED_MEANWHILE = "Your choices for this room changed. Look again."
NOTHING_TO_CHANGE = "Nothing to change."
# The same rule as sessions' check_picks (roles/room_limits.py).
MAX_PICKS = 64
PICK_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}(__[A-Za-z0-9_-]{1,64}){0,2}(__\*)?")
MAX_SEPARATORS = 2


class AccessRefused(ValueError):  # noqa: N818 (names the outcome)
    """A choice can't be read or saved now; str() says why, for the person."""


@dataclass(frozen=True)
class AccessChange:
    """What to change (None: leave it) and the rev the person was looking at."""

    tool_picks: tuple[str, ...] | None = None
    room_full_auto: bool | None = None
    contribute: bool | None = None
    was: int | None = None


def _access(settings: RoomSettings) -> Access:
    return Access(
        settings.tool_picks, settings.room_full_auto, settings.contribute, settings.access_rev
    )


def read_access(engine: Any, state_dir: Path, room_id: str) -> Access:
    """The choices as they count now.

    Raises:
        AccessRefused: we can't tell yet ("off" would be untrue).
        StoreError: the settings file is unreadable.
    """
    with agreed(engine, room_id) as agreement:
        if agreement is None:
            entry = get_room(state_dir, room_id)
            # A room we left isn't open either; there it really is all off.
            if entry is not None and entry.status == "member":
                raise AccessRefused(ROOM_NOT_READY)
        return _access(read_choices(state_dir, room_id, agreement))


def check_picks(picks: Sequence[str]) -> tuple[str, ...]:
    """`picks` as a tuple.

    Raises:
        AccessRefused: too many, a repeat, or a name sessions would refuse (or must never get).
    """
    if len(picks) > MAX_PICKS:
        raise AccessRefused(f"Pick at most {MAX_PICKS} tools.")
    for pick in picks:
        if not isinstance(pick, str) or not _is_pick(pick):
            raise AccessRefused("Each pick must be a tool name or mcp__<server>__<tool or *>.")
    if len(set(picks)) != len(picks):
        raise AccessRefused("A tool is picked twice.")
    return tuple(picks)


def _is_pick(pick: str) -> bool:
    if pick.startswith("mcp__sessions") or not PICK_PATTERN.fullmatch(pick):
        return False
    if "*" in pick:  # only every tool of one named server, never "mcp__*"
        parts = pick.split("__")
        return len(parts) == 3 and parts[0] == "mcp" and bool(parts[1].strip("_"))
    return pick.count("__") <= MAX_SEPARATORS


def set_access(engine: Any, state_dir: Path, room_id: str, change: AccessChange) -> Access:
    """Save `change` and return the choices as they then count.

    Raises:
        AccessRefused: nothing to change, a bad pick, an old rev, or we can't turn things on now.
        StoreError: the settings file is unreadable or the result invalid.
    """
    values = {
        name: value
        for name, value in (
            ("tool_picks", change.tool_picks),
            ("room_full_auto", change.room_full_auto),
            ("contribute", change.contribute),
        )
        if value is not None
    }
    if not values:
        raise AccessRefused(NOTHING_TO_CHANGE)
    if "tool_picks" in values:
        values["tool_picks"] = check_picks(values["tool_picks"])
    only_off = not any(values.values())

    def apply(settings: RoomSettings) -> RoomSettings:
        # Turning off may come without a rev; turning on never may.
        if change.was != settings.access_rev and not (only_off and change.was is None):
            raise AccessRefused(CHANGED_MEANWHILE)
        return replace(settings, **values, access_rev=next_rev(settings.access_rev))

    if only_off:
        update_room_settings(state_dir, room_id, apply)
        with agreed(engine, room_id) as agreement:  # may be None: all off is then the truth
            return _access(read_choices(state_dir, room_id, agreement))
    with agreed(engine, room_id) as agreement:
        try:
            return _access(change_choices(state_dir, room_id, agreement, apply))
        except ChoiceRefused as error:
            raise AccessRefused(str(error)) from error
