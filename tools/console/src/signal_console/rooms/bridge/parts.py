"""What the bridge's pieces share: its clocks, events with ids, and `room.changed` parts.

Part of rooms/bridge.
"""

import time
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from signal_console.rooms import RoomsService
from signal_console.rooms.service import CHANGED_PARTS


@dataclass(frozen=True)
class Clocks:
    """`monotonic` times the polls; `wall` judges how long ago an event was seen."""

    monotonic: Callable[[], float] = time.monotonic
    wall: Callable[[], float] = time.time


def send(service: RoomsService, name: str, data: dict[str, Any]) -> None:
    """Publish `data` as the event `name`, with a fresh id."""
    service.publish(name, {"id": uuid.uuid4().hex, **data})


def changed(service: RoomsService, room: str | None, parts: Iterable[str]) -> None:
    """`room.changed` with `parts` once each, in the contract's order; nothing for no parts."""
    ordered = sorted(set(parts), key=CHANGED_PARTS.index)
    if ordered:
        service.changed(room, *ordered)
