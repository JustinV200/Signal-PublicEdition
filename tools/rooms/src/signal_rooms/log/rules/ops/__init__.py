"""Every op's rule, merged into one table keyed by op name."""

from signal_rooms.log.rules.op_rule import OpRule
from signal_rooms.log.rules.ops import (
    admission,
    dm_ops,
    invites,
    owner_ops,
    removal,
    role_ops,
    room_ops,
)

__all__ = ["OPS"]


def _merge() -> dict[str, OpRule]:
    merged: dict[str, OpRule] = {}
    for module in (admission, invites, removal, role_ops, owner_ops, room_ops, dm_ops):
        clash = merged.keys() & module.OPS.keys()
        assert not clash, f"duplicate ops: {sorted(clash)}"
        merged.update(module.OPS)
    return merged


OPS: dict[str, OpRule] = _merge()
