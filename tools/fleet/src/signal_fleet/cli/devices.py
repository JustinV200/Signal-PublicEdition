"""`fleet devices`: this PC and the owner's other devices on the tailnet.

Read only and not tied to a move or to the main checkout, so it needs no Context: only a network.
`--json` prints one object on the last stdout line, the same shape as `fleet check`'s lines, and
nothing private: no login, address, key, id or DNS name.
"""

import json
from collections.abc import Callable
from typing import Protocol

from signal_fleet.errors import FleetError
from signal_fleet.link import UNREADABLE, Device, DevicesUnavailable


class DeviceNet(Protocol):
    """What this command needs of the network."""

    def my_devices(self) -> list[Device]: ...


def _entry(device: Device) -> dict:
    """The JSON of one device; the keys are the page's words for it."""
    return {
        "name": device.name,
        "os": device.os,
        "online": device.online,
        "last_seen": device.last_seen,
        "this_pc": device.is_this_pc,
        "phone": device.is_phone,
    }


def _plain(device: Device) -> str:
    state = "online" if device.online else f"offline, last seen {device.last_seen or 'not known'}"
    here = " (this PC)" if device.is_this_pc else ""
    return f"{device.name}{here}: {device.os or 'unknown system'}, {state}"


def devices(make_net: Callable[[], DeviceNet], as_json: bool, say: Callable[[str], None]) -> int:
    """Print the devices; returns the exit code (1 when Tailscale can't be read).

    Args:
        make_net: Builds the network (made here so a failure to start is reported as words).
        as_json: One JSON object on one line, else a list for a person.
        say: Prints a line to stdout.
    """
    try:
        found = make_net().my_devices()
    except FleetError as error:
        # Only fixed words go out: Tailscale's own messages can hold names, addresses or paths.
        problem = error if isinstance(error, DevicesUnavailable) else UNREADABLE
        say(
            json.dumps({"words": problem.words, "fix": problem.fix})
            if as_json
            else f"{problem.words} {problem.fix}"
        )
        return 1
    if as_json:
        say(json.dumps({"devices": [_entry(device) for device in found]}))
    else:
        say("\n".join(_plain(device) for device in found))
    return 0
