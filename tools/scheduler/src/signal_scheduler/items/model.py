"""The item model: its fields, who may own or create one, and new item ids.

An item (spec 7.18) is one trigger, optional conditions, a cooldown, one action and limits,
plus who it belongs to and who made it:
  {"id", "name", "trigger", "conditions", "cooldown_minutes", "action", "limits",
   "owner", "created_by", "paused", "created_at", "updated_at"}
"""

import re
import secrets

# The fields a caller writes; the rest (id, created_by, paused, times) the store sets.
EDITABLE_FIELDS = {"name", "trigger", "conditions", "cooldown_minutes", "action", "limits", "owner"}
REQUIRED_FIELDS = {"trigger", "action", "owner"}

# "owner" is the owner; "main" is the main agent; "agent:<id>" is an agent's wait.
OWNERS = ("owner", "main")
# Who made it: the console page, main (through the MCP server) or an agent (its wait).
CREATORS = ("page", "main")
# An agent's owner or creator name: AGENT_PREFIX and its id.
AGENT_PREFIX = "agent:"
AGENT_PATTERN = re.compile(AGENT_PREFIX + r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
ID_PREFIX = "s-"
ID_HEX_BYTES = 4


def is_owner(value: object) -> bool:
    """True if `value` is a valid owner: "owner", "main" or "agent:<id>"."""
    return isinstance(value, str) and (value in OWNERS or bool(AGENT_PATTERN.fullmatch(value)))


def is_creator(value: object) -> bool:
    """True if `value` is a valid creator: "page", "main" or "agent:<id>"."""
    return isinstance(value, str) and (value in CREATORS or bool(AGENT_PATTERN.fullmatch(value)))


def new_item_id() -> str:
    """A fresh random item id, such as "s-1a2b3c4d"."""
    return ID_PREFIX + secrets.token_hex(ID_HEX_BYTES)
