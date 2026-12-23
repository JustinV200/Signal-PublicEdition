"""The share "worker": publishes the `share` component and clears leftovers once, no thread."""

import logging

from signal_rooms.code.share import ShareService
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.store import StoreError, load_rooms

log = logging.getLogger(__name__)


def make(context: DaemonContext) -> None:
    """Publish `share` and sweep every room's frozen copies."""
    service = ShareService(context)
    context.add_component("share", service)
    try:
        for room in load_rooms(context.state_dir):
            service.sweep(room.room_id)
    except (StoreError, OSError) as error:
        log.warning("share: can't clear old shares: %s", error)
