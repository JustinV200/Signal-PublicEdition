"""Shared state edits for adding and removing a member (used by several op rules)."""

from collections.abc import Mapping
from dataclasses import replace

from signal_rooms.log.rules.state import MODE_LEVELS, RoomState


def without[V](mapping: Mapping[str, V], key: str) -> dict[str, V]:
    """A copy of `mapping` minus `key`."""
    return {k: v for k, v in mapping.items() if k != key}


def drop_member(state: RoomState, key: str) -> RoomState:
    """Remove `key` from members, managers, powers, grants, modes and endpoints."""
    return replace(
        state,
        members=without(state.members, key),
        managers=without(state.managers, key),
        powers=without(state.powers, key),
        grants=without(state.grants, key),
        member_modes=without(state.member_modes, key),
        endpoints=without(state.endpoints, key),
    )


def admit(
    state: RoomState,
    key: str,
    entry_hash: str,
    endpoint: str | None,
    confirmed_mode: str,
) -> RoomState:
    """Add `key` as the newest member, admitted by `entry_hash`; a kicked key is cleared.

    The member gets the lower of the room's mode and `confirmed_mode` (what a joiner agreed to,
    or a reinstated member had): a raise since then still needs their opt-in (spec 7.7a).
    Five parameters, one over the limit: they are the facts of one admission, taken from a
    `JoinRequest` in one caller and from a `Cutoff` and the entry in the other.
    """
    mode = min(state.mode, confirmed_mode, key=MODE_LEVELS.__getitem__)
    endpoints = {**state.endpoints, key: endpoint} if endpoint else dict(state.endpoints)
    return replace(
        state,
        members={**state.members, key: state.counter},
        member_modes={**state.member_modes, key: mode},
        endpoints=endpoints,
        admitted={**state.admitted, key: entry_hash},
        kicked=state.kicked - {key},
        counter=state.counter + 1,
    )


def retire_codes(state: RoomState, key: str) -> RoomState:
    """Kill every code and invite `key` made; they die with the author's power and don't revive."""
    return replace(
        state,
        codes={
            h: replace(c, revoked=True) if c.author == key else c for h, c in state.codes.items()
        },
        invites={h: i for h, i in state.invites.items() if i.author != key},
    )
