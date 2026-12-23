"""The signer's rule under random history: an admin change takes effect as today's rules would
apply it to today's state, or the caller hears what else it changed, or that it didn't happen; and
the preview says the same first. `SIGNAL_ROOMS_RANDOM_SEEDS=500` runs more rooms.
"""

import os
from types import SimpleNamespace

import pytest
from fakes.admin_world import World
from fakes.sync_room import new_signer

from signal_rooms.identity import fingerprint
from signal_rooms.log.recovery import ROOM_RULES
from signal_rooms.log.rules import RoomState, effective_mode
from signal_rooms.membership.admin import (
    AdminError,
    RotateRequest,
    preview,
    rotate_owner_key,
    transfer,
)

SEEDS = int(os.environ.get("SIGNAL_ROOMS_RANDOM_SEEDS", "14"))
HISTORY_STEPS = 9
ACTIONS = 6


def _summary(state: RoomState) -> dict:
    """What the people in the room would notice, read here without the signer's own judge."""
    return {
        "owner": state.owner,
        "members": set(state.members),
        "kicked": set(state.kicked),
        "managers": {k: state.powers[k] for k in state.managers},
        "grants": {(k, g) for k, held in state.grants.items() for g in held},
        "mode": state.mode,
        "modes": {k: effective_mode(state, k) for k in state.members},
        "settings": dict(state.settings),
        "codes": {h for h, code in state.codes.items() if not code.revoked},
        "cutoffs": {k: (c.last_aseq, c.last_item) for k, c in state.cutoffs.items()},
        "ended": state.ended,
    }


def _took_effect(op: str, fields: dict, state: RoomState) -> bool:
    """Whether the room now is what the action asked for."""
    who = fields.get("member")
    return {
        "kick": lambda: who not in state.members and who in state.kicked,
        "promote": lambda: who in state.managers,
        "demote": lambda: who in state.members and who not in state.managers,
        "reinstate": lambda: who in state.members and who not in state.kicked,
        "grant": lambda: fields["grant"] in state.grants.get(who, ()),
        "revoke": lambda: fields["grant"] not in state.grants.get(who, ()),
        "manager_powers": lambda: set(state.powers[who]) == set(fields["powers"]),
        "setting": lambda: state.settings[fields["key"]] == fields["value"],
        "mode_change": lambda: state.mode == fields["mode"],
        "transfer": lambda: state.owner == fields["to"],
    }[op]()


def _check(world: World, op: str, fields: dict, before: RoomState, result: dict) -> None:
    """The rule, for an action that was signed."""
    record = world.room.log.get(result["entry"])
    entry = SimpleNamespace(hash=record.hash, author=record.author, body=record.body)
    wanted, got = _summary(ROOM_RULES.apply(before, entry)), _summary(world.state)
    assert _took_effect(op, fields, world.state)
    if not result["also"]:
        assert got == wanted
    told = " ".join(result["also"])
    for kind in ("members", "kicked"):  # nobody comes, goes or is let back in unmentioned
        assert all(fingerprint(bytes.fromhex(k)) in told for k in got[kind] ^ wanted[kind])


def _run(world: World, name: str, op: str, fields: dict, act) -> None:
    """Preview, act, and compare the two and the room."""
    before, entries = world.state, world.room.log.hashes()
    deps = world.deps(name)
    shown = preview(deps, world.room_id, op, fields)
    assert world.room.log.hashes() == entries
    try:
        result = act(deps)
    except AdminError as refusal:
        assert (shown["allowed"], shown["reason"]) == (False, str(refusal))
        assert world.room.log.hashes() == entries
        return
    assert shown["allowed"] is (None if op == "transfer" else True)
    if op != "transfer":  # its real signature gives another hash, which can settle a tie anew
        assert [line for line in shown["lines"] if line in result["also"]] == result["also"]
        assert shown["needs_dialog"] or not result["also"]
    _check(world, op, fields, before, result)


def _rotate(world: World, code: str) -> None:
    """A rotate from a random recent parent undoes exactly what its preview lists."""
    parent, new_key = world.rng.choice(world.room.view.order[-12:]), new_signer(9).pub
    before, deps = world.room.view.order, world.deps("a")
    shown = preview(deps, world.room_id, "rotate_owner_key", {"parent": parent, "new_key": new_key})
    try:
        rotate_owner_key(deps, world.room_id, RotateRequest(code, new_key, parent))
    except AdminError as refusal:
        assert (shown["allowed"], shown["reason"]) == (False, str(refusal))
        return
    assert shown["allowed"] is None and world.state.owner == new_key
    undone = [h for h in before if not world.room.view.is_placed(h)]
    assert [row["hash"] for row in shown["voids"]] == undone


@pytest.mark.parametrize("seed", range(SEEDS))
def test_an_admin_action_does_what_it_says(make_cluster, seed):
    world = World(make_cluster, seed)
    world.grow(HISTORY_STEPS)
    for _ in range(ACTIONS):
        world.grow(1)
        action = world.action()
        _run(
            world, action.who, action.op, action.fields, lambda d, a=action: a.run(d, world.room_id)
        )
    code = world.log.recovery_code
    if seed % 2:
        _rotate(world, code)
        return
    heir = world.people[world.rng.choice("bcdef")].pub
    _run(
        world, "a", "transfer", {"to": heir, "stay_manager": True},
        lambda d: transfer(d, world.room_id, heir, True, code),
    )  # fmt: skip
