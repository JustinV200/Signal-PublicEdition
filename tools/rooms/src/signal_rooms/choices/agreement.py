"""What we have agreed to in a room now: the two stamps a permission is saved under.

Part of choices/. A stamp changes when what we agreed to ends (see README.md).
"""

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, NamedTuple
from weakref import WeakKeyDictionary

from signal_rooms.content import LogView
from signal_rooms.log.rules import MODE_LEVELS, effective_mode
from signal_rooms.sync import OpenRoom, admission_of, let_in_by, own_entries

_REBIND = frozenset({"device_rebind"})
_MODE_CHOICES = frozenset({"opt_in", "mode_change"})


class Agreement(NamedTuple):
    """Two sha256 hex stamps: our membership, and our mode within it. Both None: we are out."""

    membership: str | None
    mode: str | None


OUT = Agreement(None, None)
# Only a cache: a room's view is replaced whenever its log changes, so it can't go stale.
_CACHE: WeakKeyDictionary[LogView, Agreement] = WeakKeyDictionary()


def agreement_of(engine: Any, room_id: str) -> Agreement | None:
    """What we have agreed to in the room now. OUT: not in it. None: can't tell yet."""
    room = engine.rooms.get(room_id)
    if room is None:
        return None
    with room.lock:
        if room.view.room_id is None:
            return None
        # A log file we couldn't read: its entry may change the answer, so don't judge yet.
        if any(room.log.get(h) is None for h in room.unread):
            return None
        cached = _CACHE.get(room.view)
        if cached is None:
            cached = _CACHE[room.view] = _work_out(engine, room, room_id)
        return cached


@contextmanager
def agreed(engine: Any, room_id: str) -> Iterator[Agreement | None]:
    """The agreement, with the room locked until the block ends.

    Read or change choices inside the block, or a slow reader can judge a new choice by its old
    agreement and wipe it. Yields None when `engine` is None or the room isn't open.
    """
    room = None if engine is None else engine.rooms.get(room_id)
    if room is None:
        yield None
        return
    with room.lock:
        yield agreement_of(engine, room_id)


def _work_out(engine: Any, room: OpenRoom, room_id: str) -> Agreement:
    """`agreement_of` for a room that can be judged. The caller holds `room.lock`."""
    admission = admission_of(engine, room_id)
    state = room.view.current()
    if admission is None or state.ended or state.endpoints.get(room.own_key) != engine.own_node:
        return OUT
    membership = _digest("membership", admission, *own_entries(room, _REBIND))
    mode = effective_mode(state, room.own_key)
    assert mode is not None  # admission_of answered, so we are a member
    return Agreement(
        membership,
        _digest(
            "mode",
            membership,
            mode,
            _last_lowering(room, mode) or "-",
            *own_entries(room, _MODE_CHOICES),
        ),
    )


def _last_lowering(room: OpenRoom, mode: str) -> str | None:
    """The last placed mode_change to below `mode` that is placed after what let us in.

    Lowerings from before we asked to join don't count: a former owner can add them for ever.
    """
    view = room.view
    since = view.position(let_in_by(room))

    def lowers(entry_hash: str) -> bool:
        record = room.log.get(entry_hash)
        return (
            record.body["op"] == "mode_change"
            and MODE_LEVELS[record.body["mode"]] < MODE_LEVELS[mode]
            and view.position(entry_hash) > since
        )

    return view.latest(lowers)


def _digest(*parts: str) -> str:
    """sha256 over the parts; they are fixed words and hex, so they can't run together."""
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()
