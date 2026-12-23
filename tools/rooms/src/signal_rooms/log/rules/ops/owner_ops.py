"""Rules for who owns the room: transfer, step-down, recovery commit and rotate owner key."""

from collections.abc import Mapping
from dataclasses import replace

from signal_rooms.log.rules.op_rule import EntryView, Hooks, OpRule
from signal_rooms.log.rules.ops.member_edit import retire_codes, without
from signal_rooms.log.rules.roles import is_member, is_owner, successor
from signal_rooms.log.rules.state import Cutoff, RoomState

ALL_POWERS = frozenset({"invite", "shared_files", "clear"})


def hand_over(
    state: RoomState, new_owner: str, entry_hash: str, old_owner_stays: bool
) -> RoomState:
    """Make `new_owner` the owner at `entry_hash` and retire the recovery key.

    The old owner becomes a manager (newest promotion) if it stays, else a plain member; a
    caller whose old owner is gone (leave) drops it from `members` first. The new owner must
    commit a fresh recovery key before anything else (`recovery_pending`).
    """
    state = retire_codes(state, state.owner) if state.owner else state
    managers = without(state.managers, new_owner)
    powers = without(state.powers, new_owner)
    counter = state.counter
    if old_owner_stays and state.owner in state.members:
        managers[state.owner] = counter
        powers[state.owner] = ALL_POWERS
        counter += 1
    return replace(
        state,
        owner=new_owner,
        managers=managers,
        powers=powers,
        grants=without(state.grants, new_owner),
        counter=counter,
        recovery_key=None,
        recovery_pending=True,
        owner_epoch=entry_hash,
    )


def _check_transfer(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    if not is_owner(state, entry.author):
        return "only the owner can transfer ownership"
    target = entry.body["to"]
    if target == entry.author or not is_member(state, target):
        return "`to` must be another member"
    return hooks.recovery(state, entry)


def _apply_transfer(state: RoomState, entry: EntryView) -> RoomState:
    return hand_over(state, entry.body["to"], entry.hash, entry.body["stay_manager"])


def _check_step_down(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    if not is_owner(state, entry.author):
        return "only the owner can step down"
    if successor(state, entry.author) is None:
        return "there is no one to take over"
    return hooks.recovery(state, entry)


def _apply_step_down(state: RoomState, entry: EntryView) -> RoomState:
    heir = successor(state, entry.author)
    assert heir is not None  # check() guaranteed a successor
    return hand_over(state, heir, entry.hash, entry.body["stay_manager"])


def _stale_recovery_key(state: RoomState, entry: EntryView) -> bool:
    """True when the committed recovery key is the signer's own or the current one."""
    committed = entry.body["recovery_key"]["public_key"]
    current = (state.recovery_key or {}).get("public_key")
    # A rotate's `new_key` is the new owner identity, which can't be its recovery key either.
    return committed in (entry.author, current, entry.body.get("new_key"))


def _check_recovery_commit(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    # Only while pending: otherwise a stolen identity key could commit its own recovery key
    # and then transfer the room with it.
    if not is_owner(state, entry.author):
        return "only the owner can commit a recovery key"
    if _stale_recovery_key(state, entry):
        return "the recovery key must be a fresh one"
    return None if state.recovery_pending else "no recovery key is waiting to be committed"


def _apply_recovery_commit(state: RoomState, entry: EntryView) -> RoomState:
    return replace(state, recovery_key=entry.body["recovery_key"], recovery_pending=False)


def _check_rotate(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    if state.recovery_key is None or entry.author != state.recovery_key["public_key"]:
        return "not signed by the current recovery key"
    if _stale_recovery_key(state, entry):
        return "the new recovery key must be a fresh one"
    if entry.body["new_key"] in state.kicked:
        return "new key was kicked"
    return hooks.recovery(state, entry)


def _apply_rotate(state: RoomState, entry: EntryView) -> RoomState:
    """Swap the owner's identity key; `ended` is left alone (U07 drops a voided end)."""
    old, new = state.owner, entry.body["new_key"]
    assert old is not None  # check() guaranteed a recovery key, which only a live owner has

    was_in = is_member(state, new)  # their new PC, let in like anyone; else a key nobody knew

    def moved[V](mapping: Mapping[str, V]) -> dict[str, V]:
        if was_in:
            return without(mapping, old)
        return {(new if k == old else k): v for k, v in mapping.items()}

    cutoff = Cutoff(
        entry.hash, entry.body["last_aseq"], entry.body["last_item"], state.member_modes[old]
    )
    state = retire_codes(state, old)
    # Pending joins keep their voters, with the old key replaced, so they can still finish. A new
    # owner who was in has a vote of their own: then the old key's goes (requests.py).
    voter = {} if was_in else {old: new}
    requests = {
        h: replace(
            r,
            voters=frozenset(voter.get(k, k) for k in r.voters),
            approvals=frozenset(voter.get(k, k) for k in r.approvals),
        )
        for h, r in state.requests.items()
    }
    return replace(
        state,
        requests=requests,
        owner=new,
        members=moved(state.members),
        member_modes=moved(state.member_modes),
        endpoints=without(state.endpoints, old),
        cutoffs={**state.cutoffs, old: cutoff},
        managers=without(state.managers, new),
        powers=without(state.powers, new),
        grants=without(state.grants, new),
        admitted=state.admitted if was_in else {**state.admitted, new: entry.hash},
        recovery_key=entry.body["recovery_key"],
        owner_epoch=entry.hash,
    )


OPS: dict[str, OpRule] = {
    "transfer": OpRule(_check_transfer, _apply_transfer),
    "step_down": OpRule(_check_step_down, _apply_step_down),
    "recovery_commit": OpRule(_check_recovery_commit, _apply_recovery_commit),
    "rotate_owner_key": OpRule(_check_rotate, _apply_rotate),
}
