"""The /member_relay routes: show a room's relay, switch it on or off, set this PC's address.

`set` and `address` are console only, because turning a relay on opens a port to the internet.
"""

from dataclasses import replace
from typing import Any

from signal_rooms.checks import (
    Check,
    CheckError,
    bool_field,
    check_object,
    hex_field,
    int_field,
    nullable,
    text_field,
)
from signal_rooms.choices import ChoiceRefused, agreed, change_choices, read_choices
from signal_rooms.daemon.api.route_types import CONSOLE_ONLY, Route
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import ServiceError
from signal_rooms.member_relay import (
    MAX_PORT_BASE,
    MAX_RELAYED_ROOMS,
    MIN_PORT_BASE,
    MemberRelayError,
    RelayHostConfig,
    check_public_ip,
    relay_members,
    update_config,
)
from signal_rooms.store import StoreError, update_room_settings

_ROOM: dict[str, Check] = {"room": hex_field(64)}
_SET: dict[str, Check] = {**_ROOM, "on": bool_field()}
_ADDRESS: dict[str, Check] = {
    "public_ip": nullable(text_field(64)),
    "port_base": int_field(MIN_PORT_BASE, MAX_PORT_BASE),
}


def _checked(body: dict[str, Any], required: dict[str, Check]) -> dict[str, Any]:
    try:
        return check_object(body, required)
    except CheckError as error:
        raise ServiceError(str(error)) from error


def _show(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    data = _checked(body, _ROOM)
    return context.component("member_relay").describe(data["room"])


def _check_may_relay(context: DaemonContext, room_id: str) -> None:
    """Raise ServiceError unless we are a member of a live room and have a free slot."""
    engine = context.component("sync")
    room = engine.rooms.get(room_id)
    if room is None or room.index_status != "member" or room.own_status() != "member":
        raise ServiceError("you aren't a member of that room")
    if room.ended:
        raise ServiceError("that room has ended")
    # Only live rooms we're in hold one of the slots.
    others = [r for r in engine.rooms.all() if r.room_id != room_id and relay_members(engine, r)]
    on = sum(_is_on(context, r.room_id) for r in others)
    if on >= MAX_RELAYED_ROOMS:
        raise ServiceError(f"at most {MAX_RELAYED_ROOMS} rooms can be relayed")


def _is_on(context: DaemonContext, room_id: str) -> bool:
    """A room's switch; one with unreadable settings runs no relay, so it counts as off."""
    try:
        with agreed(context.component("sync"), room_id) as agreement:
            return read_choices(context.state_dir, room_id, agreement).member_relay
    except StoreError:
        return False


def _set(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    data = _checked(body, _SET)
    host = context.component("member_relay")
    try:
        if data["on"]:
            _check_may_relay(context, data["room"])
            _turn_on(context, data["room"])
        elif context.component("sync").rooms.get(data["room"]) is None:
            raise ServiceError("no such room")
        else:  # turning off needs no agreement
            update_room_settings(
                context.state_dir, data["room"], lambda s: replace(s, member_relay=False)
            )
    except (StoreError, ChoiceRefused) as error:
        raise ServiceError(str(error)) from error
    return host.describe(data["room"])


def _turn_on(context: DaemonContext, room_id: str) -> None:
    """Save the switch under what we have agreed to now. Raises ChoiceRefused."""
    with agreed(context.component("sync"), room_id) as agreement:
        change_choices(
            context.state_dir, room_id, agreement, lambda s: replace(s, member_relay=True)
        )


def _address(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    data = _checked(body, _ADDRESS)
    try:
        ip = check_public_ip(data["public_ip"])
        # A new port base means new ports; the same one keeps each room's port.
        update_config(
            context.state_dir,
            lambda old: RelayHostConfig(
                ip, data["port_base"], old.ports if old.port_base == data["port_base"] else {}
            ),
        )
    except (MemberRelayError, OSError) as error:
        raise ServiceError(str(error)) from error
    return {"public_ip": ip, "port_base": data["port_base"]}


ROUTES = [
    Route("/member_relay/show", _show),
    Route("/member_relay/set", _set, CONSOLE_ONLY),
    Route("/member_relay/address", _address, CONSOLE_ONLY),
]
