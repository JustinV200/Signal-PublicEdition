"""The routes that answer `not_built` at once: no daemon call, no dialog.

Part of rooms/actions. Their daemon paths are left out of `rooms/power/paths.py`, so nothing
else can call them either.
"""

from typing import Any

from signal_console.rooms.actions.model import Action, Call
from signal_console.rooms.errors import not_built


async def _not_yet(call: Call) -> dict[str, Any]:
    raise not_built()


def _held(tail: str, *fields: str) -> Action:
    """A held route with the contract's body keys."""
    return Action(tail, frozenset(fields), _not_yet)


HELD: tuple[Action, ...] = (
    # Ownership and recovery: the daemon's shapes are being redesigned (Amendment 52).
    _held("{room}/transfer", "to", "stayManager", "recoveryCode"),
    _held("{room}/step-down", "stayManager", "recoveryCode"),
    _held("{room}/rotate-plan", "parent", "lastItem"),
    _held("{room}/rotate", "recoveryCode", "parent", "lastItem"),
    # Waits for the per-room email route (Amendment 27).
    _held("{room}/email", "email", "consent"),
    # Waits for /join/invite/suggest.
    _held("{room}/suggest", "member"),
    # Not in the path table yet: /agent/stop and info, the relay caps.
    _held("{room}/stop", "ask"),
    _held("{room}/agent-info", "what"),
    _held("relay-limits", "bytesPerSec", "monthlyBytes", "newConnsPerMin"),
)
