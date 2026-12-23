"""Rules for grants, promotion, demotion and manager powers."""

from dataclasses import replace

from signal_rooms.log.rules.op_rule import EntryView, Hooks, OpRule
from signal_rooms.log.rules.ops.member_edit import retire_codes, without
from signal_rooms.log.rules.ops.owner_ops import ALL_POWERS
from signal_rooms.log.rules.roles import is_manager, is_owner, is_plain_member
from signal_rooms.log.rules.state import RoomState


def _check_grant_edit(state: RoomState, entry: EntryView, *, adding: bool) -> str | None:
    if not (is_owner(state, entry.author) or is_manager(state, entry.author)):
        return "only the owner or a manager can change grants"
    member = entry.body["member"]
    if not is_plain_member(state, member):
        return "grants go to plain members only"
    held = entry.body["grant"] in state.grants.get(member, frozenset())
    if adding == held:
        return "member already holds that grant" if adding else "member doesn't hold that grant"
    return None


def _check_grant(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    return _check_grant_edit(state, entry, adding=True)


def _check_revoke(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    return _check_grant_edit(state, entry, adding=False)


def _apply_grant(state: RoomState, entry: EntryView) -> RoomState:
    member = entry.body["member"]
    held = state.grants.get(member, frozenset())
    return replace(state, grants={**state.grants, member: held | {entry.body["grant"]}})


def _apply_revoke(state: RoomState, entry: EntryView) -> RoomState:
    member = entry.body["member"]
    held = state.grants.get(member, frozenset()) - {entry.body["grant"]}
    state = replace(state, grants={**state.grants, member: held})
    return retire_codes(state, member) if entry.body["grant"] == "invite" else state


def _check_promote(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    if not is_owner(state, entry.author):
        return "only the owner can promote"
    return None if is_plain_member(state, entry.body["member"]) else "target isn't a plain member"


def _apply_promote(state: RoomState, entry: EntryView) -> RoomState:
    member = entry.body["member"]
    return replace(
        state,
        managers={**state.managers, member: state.counter},
        powers={**state.powers, member: ALL_POWERS},  # a new manager holds every power
        grants=without(state.grants, member),
        counter=state.counter + 1,
    )


def _check_demote(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    if not is_owner(state, entry.author):
        return "only the owner can demote"
    return None if is_manager(state, entry.body["member"]) else "target isn't a manager"


def _apply_demote(state: RoomState, entry: EntryView) -> RoomState:
    member = entry.body["member"]
    state = replace(
        state, managers=without(state.managers, member), powers=without(state.powers, member)
    )
    return retire_codes(state, member)


def _check_powers(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    if not is_owner(state, entry.author):
        return "only the owner can set manager powers"
    return None if is_manager(state, entry.body["member"]) else "target isn't a manager"


def _apply_powers(state: RoomState, entry: EntryView) -> RoomState:
    powers = frozenset(entry.body["powers"])
    member = entry.body["member"]
    state = replace(state, powers={**state.powers, member: powers})
    return state if "invite" in powers else retire_codes(state, member)


OPS: dict[str, OpRule] = {
    "grant": OpRule(_check_grant, _apply_grant),
    "revoke": OpRule(_check_revoke, _apply_revoke),
    "promote": OpRule(_check_promote, _apply_promote),
    "demote": OpRule(_check_demote, _apply_demote),
    "manager_powers": OpRule(_check_powers, _apply_powers),
}
