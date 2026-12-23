"""The Code tab's actions that can raise a desktop dialog: linked repos and waiting files.

See the README one folder up.
"""

from signal_console.rooms.actions.asking.code_sharing import repos, shares
from signal_console.rooms.actions.asking.code_sharing.share_bytes import SharedFile
from signal_console.rooms.actions.model import Action

ACTIONS: tuple[Action, ...] = (*repos.ACTIONS, *shares.ACTIONS)

__all__ = ["ACTIONS", "SharedFile"]
