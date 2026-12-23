"""RoomsService: what the console's routes, provider and bridge share about rooms."""

import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import aiohttp

from signal_console.rooms.daemon import RoomsClient
from signal_console.rooms.hold import Hold
from signal_console.rooms.leases import RoomLeases
from signal_console.rooms.power import (
    Confirm,
    Gate,
    GuardedClient,
    RoomLocks,
    ShownSkills,
    never_ask,
)
from signal_console.rooms.ui_state import UI_FILE, RoomsUiState

LISTING_HOLD_S = 2.0
# The `parts` a room.changed event may name, in the order of API contract part 7.
CHANGED_PARTS = (
    "list",
    "head",
    "members",
    "codes",
    "files",
    "agent",
    "skills",
    "settings",
    "code",
    "shares",
    "thread",
)

Publish = Callable[[str, dict[str, Any]], None]


@dataclass
class RoomsService:
    """The rooms parts, under `Services.rooms`.

    Attributes:
        client: The daemon client; it can't send what needs a dialog.
        ui: The page's saved values.
        leases: The rooms being looked at.
        publish: Sends an event to the open pages (EventHub.publish).
        listing_hold: The shared read of the room list.
        gate: Sends what needs a dialog.
        locks: The setting locks, the same ones the gate takes.
        shown_skills: The skill reviews handed to a page.
        shown_shares: The waiting files handed to a page whole, by (room, share) and hash.
    """

    client: GuardedClient
    ui: RoomsUiState
    leases: RoomLeases
    publish: Publish
    listing_hold: Hold[dict[str, Any]]
    gate: Gate = field(default_factory=Gate, repr=False)
    locks: RoomLocks = field(default_factory=RoomLocks, repr=False)
    shown_skills: ShownSkills = field(default_factory=ShownSkills, repr=False)
    shown_shares: ShownSkills = field(default_factory=ShownSkills, repr=False)

    def for_phone(self) -> "RoomsService":
        """The service the phone door gets: it reads and sends content, and can't ask or sign."""
        return replace(
            self,
            client=self.client.for_phone(),
            # Its own list: the phone may read less, and neither may be handed the other's.
            listing_hold=self.listing_hold.twin(),
            gate=Gate(),
            shown_skills=ShownSkills(),
            shown_shares=ShownSkills(),
        )

    def changed(self, room: str | None, *parts: str) -> None:
        """Tell the pages to re-read `parts` of `room` (None: the list). Call after each write.

        Raises:
            ValueError: A part the contract doesn't name.
        """
        unknown = set(parts).difference(CHANGED_PARTS)
        if unknown:
            raise ValueError(f"not room parts: {sorted(unknown)}")
        self.listing_hold.drop()
        event = {"id": uuid.uuid4().hex, "room": room, "parts": list(parts)}
        self.publish("room.changed", event)


def make_rooms_service(
    session: aiohttp.ClientSession,
    daemon_dir: Path,
    state_dir: Path,
    publish: Publish,
    clock: Callable[[], float] = time.monotonic,
    confirm: Confirm = never_ask,
) -> RoomsService:
    """The service for one server.

    Args:
        session: The HTTP client for the daemon calls.
        daemon_dir: The rooms daemon's state folder.
        state_dir: The console's .state folder.
        publish: EventHub.publish.
        clock: Seconds that only move forward; tests pass a fake.
        confirm: The desktop dialog. Only the real server passes one.
    """
    raw, locks = RoomsClient(session, daemon_dir), RoomLocks()
    return RoomsService(
        GuardedClient(raw),
        RoomsUiState(state_dir / UI_FILE),
        RoomLeases(clock),
        publish,
        Hold(LISTING_HOLD_S, clock),
        gate=Gate(raw, locks, confirm),
        locks=locks,
    )
