"""Schemas for the room-level ops: create, recovery, rotate, mode, settings, clear, end."""

from signal_rooms.checks import int_field, nullable, one_of
from signal_rooms.log.entries.fields import (
    ANY,
    BESIDE,
    HASH,
    KEY,
    MODE,
    MODEL,
    NAME,
    NODE,
    PAYER,
    RECOVERY_KEY,
    cut_off_rule,
    payer_rule,
)
from signal_rooms.log.entries.op_schema import OpSchema

__all__ = ["OPS", "SETTING_VALUE_CHECKS"]

# What a `setting` value must be, by the setting's key.
SETTING_VALUE_CHECKS = {"name": NAME, "model": MODEL, "payer": PAYER}


def setting_rule(body: dict) -> str | None:
    """The value must fit its key; a payer must also pass the payer rule."""
    problem = SETTING_VALUE_CHECKS[body["key"]](body["value"])
    if problem is None and body["key"] == "payer":
        problem = payer_rule(body["value"])
    return f"value: {problem}" if problem else None


def dm_rule(body: dict) -> str | None:
    """A direct message names the other person and their device, and starts as chat only."""
    if ("dm_with" in body) != ("dm_node" in body):
        return "a direct message needs both dm_with and dm_node"
    if "dm_with" in body and body["mode"] != "chat_only":
        return "a direct message is chat only"
    return None


OPS: dict[str, OpSchema] = {
    "create": OpSchema(
        {"name": NAME, "mode": MODE, "recovery_key": RECOVERY_KEY, "endpoint": NODE},
        optional={"owner_name": NAME, "dm_with": KEY, "dm_node": NODE},
        rule=dm_rule,
    ),
    "recovery_commit": OpSchema({"recovery_key": RECOVERY_KEY}),
    # Signed by the current recovery key; `recovery_key` is the fresh commit.
    "rotate_owner_key": OpSchema(
        {
            "new_key": KEY,
            "last_aseq": nullable(int_field()),
            "last_item": nullable(HASH),
            "recovery_key": RECOVERY_KEY,
        },
        optional={"beside": BESIDE},
        rule=cut_off_rule,
    ),
    "mode_change": OpSchema({"mode": MODE}),
    "opt_in": OpSchema({"mode": MODE}),
    "setting": OpSchema({"key": one_of(*SETTING_VALUE_CHECKS), "value": ANY}, rule=setting_rule),
    "clear": OpSchema({}),
    "end": OpSchema({}),
}
