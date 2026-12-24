"""The link between the two PCs: pairing, the new PC's door, the old PC's client and Tailscale.

Public API of signal_fleet.link.
"""

from signal_fleet.link.client import Client, Outbox
from signal_fleet.link.connection import Connection
from signal_fleet.link.door import ROUTES, Door, open_door
from signal_fleet.link.pairing import Gate
from signal_fleet.link.routes import Inbox, Routes
from signal_fleet.link.tailscale import (
    SERVE_PORT,
    UNREADABLE,
    Device,
    DevicesUnavailable,
    Me,
    Net,
    PeerPc,
    TailscaleNet,
)

__all__ = [
    "ROUTES",
    "SERVE_PORT",
    "UNREADABLE",
    "Client",
    "Connection",
    "Device",
    "DevicesUnavailable",
    "Door",
    "Gate",
    "Inbox",
    "Me",
    "Net",
    "Outbox",
    "PeerPc",
    "Routes",
    "TailscaleNet",
    "open_door",
]
