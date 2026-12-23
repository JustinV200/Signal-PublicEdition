"""Schemas for the two ops only a direct message has: the other person's join and the folder."""

from signal_rooms.checks import bool_field
from signal_rooms.log.entries.fields import NAME, NODE
from signal_rooms.log.entries.op_schema import OpSchema

__all__ = ["OPS"]

OPS: dict[str, OpSchema] = {
    # By the person the create entry names (`dm_with`); it needs no code, invite or vote.
    "dm_join": OpSchema({"endpoint": NODE, "name": NAME}),
    # On is one person's yes; off clears both.
    "dm_folder": OpSchema({"on": bool_field()}),
}
