"""Schemas for the grant, promotion, power, transfer and step-down ops (spec 7.7 roles).

No op carries a `role` field: roles come only from replaying the log.
"""

from signal_rooms.checks import bool_field, list_field
from signal_rooms.log.entries.fields import BESIDE, GRANT, KEY, POWER, RECOVERY_SIG
from signal_rooms.log.entries.op_schema import OpSchema

__all__ = ["OPS"]

_MEMBER_GRANT = {"member": KEY, "grant": GRANT}
_MEMBER = {"member": KEY}

OPS: dict[str, OpSchema] = {
    "grant": OpSchema(_MEMBER_GRANT),
    "revoke": OpSchema(_MEMBER_GRANT),
    "promote": OpSchema(_MEMBER),
    "demote": OpSchema(_MEMBER),
    # `powers` is the full new set, not a delta.
    "manager_powers": OpSchema({"member": KEY, "powers": list_field(POWER, 3, unique=True)}),
    "transfer": OpSchema(
        {"to": KEY, "stay_manager": bool_field(), "recovery_sig": RECOVERY_SIG},
        optional={"beside": BESIDE},
    ),
    # The successor is chosen by rule, not named.
    "step_down": OpSchema(
        {"stay_manager": bool_field(), "recovery_sig": RECOVERY_SIG}, optional={"beside": BESIDE}
    ),
}
