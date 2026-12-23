"""The two writes that give a room something of this PC's: opting in and agents' file sharing.

Public API: `ACTIONS`. Part of rooms/actions/asking.
"""

from signal_console.rooms.actions.asking.given import optin, sharing
from signal_console.rooms.actions.model import Action

ACTIONS: tuple[Action, ...] = (optin.ACTION, sharing.ACTION)

__all__ = ["ACTIONS"]
