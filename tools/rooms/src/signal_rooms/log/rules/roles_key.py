"""A hashable fingerprint of everything `RoomRules.check` reads from a RoomState."""

from collections.abc import Hashable, Mapping

from signal_rooms.log.rules.state import RoomState


def _items(mapping: Mapping) -> frozenset:
    return frozenset(mapping.items())


def roles_key(state: RoomState) -> Hashable:
    """Equal keys mean `check` answers the same for any entry.

    Covers roles (owner, members with standing, managers with promotion order, powers, grants),
    kicks, the join flow (requests, codes, invites, admissions, and which entry last cut each
    person off), the modes `opt_in` and
    `mode_change` read, the recovery key, `owner_epoch` (U09's recovery check) and the end.
    Settings, endpoints, the rest of a cut-off and the counter are never read by a check, so
    they're left out.
    """
    recovery = tuple(sorted((state.recovery_key or {}).items()))
    return (
        state.created,
        state.ended,
        state.owner,
        _items(state.members),
        _items(state.managers),
        _items(state.powers),
        _items(state.grants),
        state.kicked,
        _items(state.admitted),
        frozenset((key, cutoff.entry) for key, cutoff in state.cutoffs.items()),
        _items(state.codes),
        _items(state.invites),
        _items(state.requests),
        state.mode,
        _items(state.member_modes),
        state.lowered,
        recovery,
        state.recovery_pending,
        state.owner_epoch,
        state.dm,
    )
