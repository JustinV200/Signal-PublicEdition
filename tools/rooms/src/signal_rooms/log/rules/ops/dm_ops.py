"""Rules for a direct message's own ops: the other person's join and the folder's two yeses.

The gate (rules.py) lets these through only in a direct message, so `state.dm` is set here.
"""

from dataclasses import replace

from signal_rooms.log.rules.op_rule import EntryView, Hooks, OpRule
from signal_rooms.log.rules.ops.member_edit import admit
from signal_rooms.log.rules.state import RoomState


def _check_join(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    if entry.author != state.dm.partner:
        return "only the person the direct message names can join it"
    if entry.author in state.members or entry.author in state.cutoffs:
        return "you can't join this direct message again"
    return None


def _apply_join(state: RoomState, entry: EntryView) -> RoomState:
    return admit(state, entry.author, entry.hash, entry.body["endpoint"], "chat_only")


def _check_folder(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    return None  # the generic gate already requires a member


def _apply_folder(state: RoomState, entry: EntryView) -> RoomState:
    # Either person turns it off alone, so on again takes two new yeses.
    if entry.body["on"]:
        dm = replace(state.dm, yes=state.dm.yes | {entry.author})
    else:
        dm = replace(state.dm, yes=frozenset(), off=entry.hash)
    return replace(state, dm=dm)


OPS: dict[str, OpRule] = {
    "dm_join": OpRule(_check_join, _apply_join),
    "dm_folder": OpRule(_check_folder, _apply_folder),
}
