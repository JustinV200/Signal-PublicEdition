"""`fleet status` and `fleet check`: read only, for the owner and for setup."""

import json
import sys

from signal_fleet import checklist
from signal_fleet.cli.context import FLEET, Context
from signal_fleet.cli.ops import read_record
from signal_fleet.errors import FleetError
from signal_fleet.machine import identity_is_moved
from signal_fleet.move import Arrival, Departure

_OFF = "Signal is off on this PC."


def status_lines(ctx: Context) -> list[str]:
    """The phase, the other PC, what's off and the one command to run next."""
    arrival = read_record(ctx.paths.arrival, Arrival)
    departure = read_record(ctx.paths.departure, Departure)
    if arrival and arrival.phase != "done":
        return _arriving(arrival)
    if departure:
        return _departing(ctx, departure)
    if arrival:
        left = len(checklist.open_items(ctx.paths))
        lines = [f"This PC took over from {arrival.peer_name}. The move is finished."]
        if left:
            lines += [f"{left} checklist lines are open.", f"Next: `{FLEET} checklist`"]
        return lines
    return ["No move is under way on this PC."]


def _arriving(arrival: Arrival) -> list[str]:
    old = arrival.peer_name
    both = f"Next: `{FLEET} migrate --new` here, and `migrate --old` on {old}."
    if arrival.phase == "receiving":
        return [f"Being copied from {old}. {_OFF}", both, f"To stop it: `{FLEET} cancel`"]
    if arrival.phase == "ready":
        return [
            f"Everything from {old} is here and checked, waiting for {old} to hand over. {_OFF}",
            both,
            f"If {old} is gone for good: `{FLEET} finish-alone`",
        ]
    return [
        f"{old} has handed over, and this PC hasn't finished taking over. {_OFF}",
        f"Next: `{FLEET} migrate --new` here.",
    ]


def _departing(ctx: Context, departure: Departure) -> list[str]:
    new = departure.peer_name
    moved_identity = departure.has_identity and identity_is_moved(ctx.paths)
    if departure.phase == "finished":
        return [
            f"This PC moved to {new}. {_OFF}",
            f"Next: nothing here. If {new} is gone for good: `{FLEET} take-back`",
        ]
    if departure.phase == "moved" or moved_identity:
        return [
            f"This PC has handed over to {new}, which may not have heard yet. {_OFF}",
            f"Next: `{FLEET} migrate` on both PCs. If {new} is gone for good: `{FLEET} take-back`",
        ]
    return [
        f"A move to {new} is under way; nothing is handed over yet. {_OFF}",
        f"Next: `{FLEET} migrate --old` here, with `migrate --new` on {new}. To undo it: "
        f"`{FLEET} cancel`",
    ]


def check(ctx: Context) -> int:
    """One JSON line for setup: whether Tailscale is ready here. Exit 1 when it isn't."""
    try:
        me = ctx.net.me()
    except FleetError as error:
        fix = "Install Tailscale and sign in with the same login on both PCs."
        command = "tailscale status" if sys.platform == "win32" else "sudo tailscale up"
        ctx.say(json.dumps({"words": str(error), "fix": fix, "command": command}))
        return 1
    ctx.say(json.dumps({"words": f"Tailscale is ready (this PC is {me.name})"}))
    return 0
