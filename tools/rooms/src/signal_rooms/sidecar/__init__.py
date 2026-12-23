"""signal_rooms.sidecar: the iroh sidecar's client and its supervising process."""

from signal_rooms.sidecar.client import (
    HttpSidecarLink,
    MsgLink,
    SidecarLink,
    read_sidecar_state,
)
from signal_rooms.sidecar.client_checks import MAX_FRAME_BYTES, SidecarError
from signal_rooms.sidecar.pair_client import MAX_PAIR_FRAME_BYTES, PairLink
from signal_rooms.sidecar.process import SidecarSupervisor
from signal_rooms.sidecar.relay_client import RelayLink, RelayStart

__all__ = [
    "MAX_FRAME_BYTES",
    "MAX_PAIR_FRAME_BYTES",
    "HttpSidecarLink",
    "MsgLink",
    "PairLink",
    "RelayLink",
    "RelayStart",
    "SidecarError",
    "SidecarLink",
    "SidecarSupervisor",
    "read_sidecar_state",
]
