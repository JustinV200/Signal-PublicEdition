"""The actions that can raise a desktop dialog: `ASKING`, one `Action` per route.

See README.md.
"""

from signal_console.rooms.actions.asking import (
    access,
    admin,
    files,
    leaving,
    roles,
    setting,
    skills,
)
from signal_console.rooms.actions.asking.code_sharing import ACTIONS as CODE_SHARING
from signal_console.rooms.actions.asking.code_sharing import SharedFile
from signal_console.rooms.actions.asking.given import ACTIONS as GIVEN
from signal_console.rooms.actions.model import Action

ASKING: tuple[Action, ...] = (
    *admin.ACTIONS,
    *roles.ACTIONS,
    setting.ACTION,
    leaving.ACTION,
    access.ACTION,
    *skills.ACTIONS,
    files.ACTION,
    *GIVEN,
    *CODE_SHARING,
)

__all__ = ["ASKING", "SharedFile"]
