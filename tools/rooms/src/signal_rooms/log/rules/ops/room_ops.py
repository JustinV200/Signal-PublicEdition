"""Rules for the room itself: create, mode, opt-in, settings, clear, end and device rebind."""

from dataclasses import replace

from signal_rooms.log.rules.op_rule import EntryView, Hooks, OpRule
from signal_rooms.log.rules.roles import can_change_settings, can_clear, is_owner
from signal_rooms.log.rules.state import MODE_LEVELS, DmState, RoomState


def _check_create(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    if state.created:
        return "room already created"
    if entry.body["recovery_key"]["public_key"] == entry.author:
        return "the recovery key can't be the owner's own key"
    if entry.body.get("dm_with") == entry.author:
        return "a direct message needs someone else"
    return None


def _apply_create(state: RoomState, entry: EntryView) -> RoomState:
    body, author = entry.body, entry.author
    return replace(
        state,
        created=True,
        owner=author,
        members={author: 0},
        mode=body["mode"],
        member_modes={author: body["mode"]},
        settings={"name": body["name"]},
        endpoints={author: body["endpoint"]},
        recovery_key=body["recovery_key"],
        admitted={author: entry.hash},
        owner_epoch=entry.hash,
        counter=1,
        dm=DmState(body["dm_with"], body["dm_node"]) if "dm_with" in body else None,
    )


def _check_mode_change(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    if not is_owner(state, entry.author):
        return "only the owner can change the mode"
    return "the room is already in that mode" if entry.body["mode"] == state.mode else None


def _lower(current: str, cap: str) -> str:
    return min(current, cap, key=MODE_LEVELS.__getitem__)


def _apply_mode_change(state: RoomState, entry: EntryView) -> RoomState:
    mode = entry.body["mode"]
    if MODE_LEVELS[mode] > MODE_LEVELS[state.mode]:
        # Up applies per member once they opt in; only the owner's own move is automatic.
        modes = {**state.member_modes, entry.author: mode}
        return replace(state, mode=mode, member_modes=modes)
    # Down applies to everyone at once: cap every member, and what a reinstate would give back.
    modes = {k: _lower(v, mode) for k, v in state.member_modes.items()}
    cutoffs = {k: replace(c, mode=_lower(c.mode, mode)) for k, c in state.cutoffs.items()}
    return replace(state, mode=mode, member_modes=modes, cutoffs=cutoffs, lowered=entry.hash)


def _check_opt_in(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    # A refused entry can count later. An opt-in mustn't: after a mode down (one signed at the same
    # time, say) and a later raise, the member is asked again.
    if state.lowered is not None and not entry.sits_on(state.lowered):
        return "it is older than the last mode down"
    level = MODE_LEVELS[entry.body["mode"]]
    if level <= MODE_LEVELS[state.member_modes.get(entry.author, state.mode)]:
        return "not above the member's current mode"
    return None if level <= MODE_LEVELS[state.mode] else "above the room's mode"


def _apply_opt_in(state: RoomState, entry: EntryView) -> RoomState:
    return replace(state, member_modes={**state.member_modes, entry.author: entry.body["mode"]})


def _check_setting(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    return None if can_change_settings(state, entry.author) else "author can't change settings"


def _apply_setting(state: RoomState, entry: EntryView) -> RoomState:
    return replace(state, settings={**state.settings, entry.body["key"]: entry.body["value"]})


def _check_clear(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    return None if can_clear(state, entry.author) else "author can't clear"


def _apply_clear(state: RoomState, entry: EntryView) -> RoomState:
    return state  # Clear is a room event for the content layer (U10); no role state changes


def _check_end(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    return None if is_owner(state, entry.author) else "only the owner can end the room"


def _apply_end(state: RoomState, entry: EntryView) -> RoomState:
    return replace(state, ended=True)


def _check_rebind(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    return None  # the generic gate already requires a member


def _apply_rebind(state: RoomState, entry: EntryView) -> RoomState:
    return replace(state, endpoints={**state.endpoints, entry.author: entry.body["endpoint"]})


OPS: dict[str, OpRule] = {
    "create": OpRule(_check_create, _apply_create),
    "mode_change": OpRule(_check_mode_change, _apply_mode_change),
    "opt_in": OpRule(_check_opt_in, _apply_opt_in),
    "setting": OpRule(_check_setting, _apply_setting),
    "clear": OpRule(_check_clear, _apply_clear),
    "end": OpRule(_check_end, _apply_end),
    "device_rebind": OpRule(_check_rebind, _apply_rebind),
}
