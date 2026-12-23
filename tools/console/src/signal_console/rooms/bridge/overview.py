"""Every room at a glance: /sync/status, /events/unread and /dm/list compared with last time.

Part of rooms/bridge. The first answer of each is the baseline and publishes nothing.
"""

from typing import Any

from signal_console.rooms import RoomsError, RoomsService, is_hex
from signal_console.rooms.bridge.calls import Calls
from signal_console.rooms.bridge.parts import changed, send
from signal_console.rooms.reads.calls import is_unread
from signal_console.rooms.shapes import unread
from signal_console.rooms.shapes.fields import rows

# A sync row's fields -> the parts that show them.
ROOM_FIELDS = ("head", "own_status", "own_mode")
# `agent`: who pays for asks is a signed setting, so another member can change it.
ROOM_PARTS = ("list", "head", "members", "codes", "agent", "settings")
# The count covers all content, so this also happens on every chat line.
ITEM_PARTS = ("files", "skills")


class Overview:
    """What the two replies said last time."""

    def __init__(self, service: RoomsService, calls: Calls) -> None:
        self._service, self._calls = service, calls
        self._rooms: dict[str, dict[str, Any]] | None = None
        self._unread: dict[str, dict[str, int]] | None = None
        self._is_unread_bad = False
        self._dms: dict[str, Any] | None = None

    async def poll(self) -> None:
        """Publish what differs from the last answers.

        Raises:
            RoomsError: The daemon can't be talked to.
        """
        await self._check_rooms()
        await self._check_unread()
        await self._check_dms()

    async def _check_dms(self) -> None:
        """Direct messages are in neither reply above, so their own list is compared."""
        try:
            reply = await self._calls.read("/dm/list")
        except RoomsError as error:
            # This one route hanging must not end the poll: live chat comes after it.
            if error.code != "daemon_timeout":
                raise
            return
        if reply is None or not isinstance(reply.get("dms"), list):
            return
        before, self._dms = self._dms, reply
        if before is None or before == reply:
            return
        changed(self._service, None, ["list"])
        old = {row.get("room"): row for row in rows(before["dms"])}
        new = {row.get("room"): row for row in rows(reply["dms"])}
        # Also one that left the rows: it is an earlier conversation now.
        for room in old.keys() | new.keys():
            if old.get(room) != new.get(room) and is_hex(room, 64):
                changed(self._service, room, ["head", "files"])

    async def _check_rooms(self) -> None:
        reply = await self._calls.read("/sync/status")
        if reply is None or not isinstance(reply.get("rooms"), list):
            return
        now = {row["room"]: row for row in rows(reply["rooms"]) if is_hex(row.get("room"), 64)}
        before, self._rooms = self._rooms, now
        if before is None:
            return
        if before.keys() != now.keys():
            changed(self._service, None, ["list"])
        for room in before.keys() & now.keys():
            old, new = before[room], now[room]
            parts: list[str] = []
            if any(old.get(field) != new.get(field) for field in ROOM_FIELDS):
                parts += ROOM_PARTS
            if old.get("items") != new.get("items"):
                parts += ITEM_PARTS
            changed(self._service, room, parts)

    async def _check_unread(self) -> None:
        reply = await self._calls.read("/events/unread")
        if reply is None:
            return
        listed = reply.get("rooms")
        rooms = listed if isinstance(listed, dict) else {}
        readable = {room: c for room, c in rooms.items() if is_unread({room: c})}
        bad = rooms.keys() - readable.keys()
        is_bad = bool(bad) or not isinstance(listed, dict)
        if is_bad and not self._is_unread_bad:
            changed(self._service, None, ["list"])  # the list's own read says it can't count
        self._is_unread_bad = is_bad
        if not isinstance(listed, dict):
            return
        # A count that can't be read isn't 0: that room keeps what was said.
        last = self._unread or {}
        now = {room: last[room] for room in bad if room in last}
        now |= {room: unread(c) for room, c in readable.items() if is_hex(room, 64)}
        before, self._unread = self._unread, now
        if before is None:
            return
        zeros = unread(None)  # a room that isn't listed has nothing unread
        for room in before.keys() | now.keys():
            counts = now.get(room, zeros)
            if counts != before.get(room, zeros):
                send(self._service, "room.unread", {"room": room, "unread": counts})
