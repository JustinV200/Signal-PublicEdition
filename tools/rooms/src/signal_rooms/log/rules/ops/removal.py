"""Rules for removing people: kick, reinstate and leave (with owner succession)."""

from dataclasses import replace

from signal_rooms.log.rules.op_rule import EntryView, Hooks, OpRule
from signal_rooms.log.rules.ops.member_edit import admit, drop_member, retire_codes
from signal_rooms.log.rules.ops.owner_ops import hand_over
from signal_rooms.log.rules.roles import (
    is_manager,
    is_member,
    is_owner,
    successor,
)
from signal_rooms.log.rules.state import Cutoff, RoomState


def _knew_admission(entry: EntryView, admitted: str) -> bool:
    """Whether a kick's author knew of the admission `admitted`. Place alone misses some: a join
    request often sits on a branch of its own, so a kick above its vote can have older marks."""
    return entry.came_after(admitted) or entry.sits_on(admitted) or entry.sits_on_vote(admitted)


def _check_kick(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    target = entry.body["member"]
    if not is_member(state, target):
        return "target isn't a member"
    if not _knew_admission(entry, state.admitted.get(target, "")):  # an old one can't count later
        return "it is older than the target's admission"
    if target == entry.author:
        return "can't kick yourself (leave instead)"
    if is_owner(state, entry.author):
        return None
    if not is_manager(state, entry.author):
        return "only the owner or a manager can kick"
    # A manager may only kick plain members, never a manager or the owner.
    if is_owner(state, target) or is_manager(state, target):
        return "a manager can only kick plain members"
    return None


def _apply_kick(state: RoomState, entry: EntryView) -> RoomState:
    target = entry.body["member"]
    cutoff = Cutoff(
        entry.hash, entry.body["last_aseq"], entry.body["last_item"], state.member_modes[target]
    )
    state = retire_codes(drop_member(state, target), target)
    return replace(state, kicked=state.kicked | {target}, cutoffs={**state.cutoffs, target: cutoff})


def _check_reinstate(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    if not is_owner(state, entry.author):
        return "only the owner can reinstate"
    member = entry.body["member"]
    if member not in state.kicked:
        return "target isn't kicked"
    return None if entry.sits_on(state.cutoffs[member].entry) else "it is older than the kick"


def _apply_reinstate(state: RoomState, entry: EntryView) -> RoomState:
    member = entry.body["member"]
    old_mode = state.cutoffs[member].mode  # a raise since the kick still needs their opt-in
    return admit(state, member, entry.hash, entry.body.get("endpoint"), old_mode)


def _check_leave(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    if state.dm is not None or not is_owner(state, entry.author):
        return None
    if "recovery_sig" not in entry.body:
        return "the owner's leave needs the recovery signature"
    return hooks.recovery(state, entry)


def _apply_leave(state: RoomState, entry: EntryView) -> RoomState:
    # A leaver is cut off like a kicked key (spec 7.7 "Kicked keys"), but isn't `kicked`.
    mode = state.member_modes[entry.author]
    cutoff = Cutoff(entry.hash, entry.body["last_aseq"], entry.body["last_item"], mode)
    state = replace(state, cutoffs={**state.cutoffs, entry.author: cutoff})
    if state.dm is not None:  # either person leaving ends it, and nobody takes over
        return replace(drop_member(state, entry.author), ended=True)
    if not is_owner(state, entry.author):
        return retire_codes(drop_member(state, entry.author), entry.author)
    heir = successor(state, entry.author)
    state = drop_member(state, entry.author)
    if heir is None:  # the last member left: the room is over
        return replace(state, owner=None, recovery_key=None, ended=True)
    return hand_over(state, heir, entry.hash, old_owner_stays=False)


OPS: dict[str, OpRule] = {
    "kick": OpRule(_check_kick, _apply_kick),
    "reinstate": OpRule(_check_reinstate, _apply_reinstate),
    "leave": OpRule(_check_leave, _apply_leave),
}
