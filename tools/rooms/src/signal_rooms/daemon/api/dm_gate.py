"""Keeps direct messages out of every route but the console's chat, presence, files and dm ones.

Part of daemon/api; route_table.py runs it before every handler. It goes by the body's `room`, the
one name every room route uses.
"""

import logging

from signal_rooms.daemon.api.request import Request
from signal_rooms.daemon.api.route_types import Caller
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import ServiceError
from signal_rooms.store import StoreError, get_room

log = logging.getLogger(__name__)
_DM_PATHS = ("/chat/", "/presence/", "/files/", "/dm/")


def refuse_outside_dms(context: DaemonContext, request: Request) -> None:
    """Refuse a request naming a direct message that may not.

    Anyone but the console is told there is no such room, with the test-signing gate on as well.

    Raises:
        ServiceError: refused, or the rooms index can't be read (nothing runs then).
    """
    room_id = request.body.get("room")
    if not isinstance(room_id, str):
        return
    try:
        entry = get_room(context.state_dir, room_id)
    except StoreError as error:
        log.warning("api: %s", error)
        raise ServiceError("The list of rooms can't be read.") from error
    if entry is None or entry.dm is None:
        return
    if request.caller != Caller.CONSOLE:
        raise ServiceError("No such room.")
    if not request.path.startswith(_DM_PATHS):
        raise ServiceError("Not available in a direct message.")
