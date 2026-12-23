"""What this PC needs to host member relays: `<state_dir>/member_relay.json`, and the address.

Part of member_relay/. The on/off switch per room is `RoomSettings.member_relay`, not here.
Addresses are IPv4 only: the relay client can't check TLS for an IPv6 literal in a url
(iroh-relay 1.7.0 passes the bracketed host on as the server name).
"""

import ipaddress
import json
import threading
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

from signal_rooms.checks import is_hex, is_int
from signal_rooms.owner_only import write_json_atomic

CONFIG_FILE = "member_relay.json"
CONFIG_VERSION = 1
DEFAULT_PORT_BASE = 7843
MAX_RELAYED_ROOMS = 4
MIN_PORT_BASE = 1024
MAX_PORT_BASE = 65535 - MAX_RELAYED_ROOMS + 1
LOOPBACK_IP = "127.0.0.1"
_KEYS = {"v", "public_ip", "port_base", "ports"}
_UPDATE_LOCK = threading.Lock()


class MemberRelayError(ValueError):
    """A member relay file, setting or address is unusable (in words)."""


@dataclass(frozen=True)
class RelayHostConfig:
    """The public address (None: take one of the sidecar's) and each room's port."""

    public_ip: str | None = None
    port_base: int = DEFAULT_PORT_BASE
    ports: Mapping[str, int] = field(default_factory=dict)


def check_public_ip(text: str | None) -> str | None:
    """`text` if it is None or an IPv4 address members could dial.

    Raises:
        MemberRelayError: anything else.
    """
    if text is None:
        return None
    try:
        ip = ipaddress.IPv4Address(text)
    except ValueError:
        raise MemberRelayError("the public address must be an IPv4 address") from None
    if ip.is_unspecified or ip.is_multicast or ip.is_loopback or ip.is_link_local or ip.is_reserved:
        raise MemberRelayError("other PCs can't reach that address")
    return str(ip)


def load_config(state_dir: Path) -> RelayHostConfig:
    """The stored config; the defaults when there is no file.

    Raises:
        MemberRelayError: the file is unreadable or invalid.
    """
    try:
        data = json.loads((state_dir / CONFIG_FILE).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return RelayHostConfig()
    except (OSError, ValueError) as error:
        raise MemberRelayError(f"can't read {CONFIG_FILE}: {error}") from None
    if not isinstance(data, dict) or set(data) != _KEYS or data["v"] != CONFIG_VERSION:
        raise MemberRelayError(f"{CONFIG_FILE} has the wrong shape or version")
    ip, base, ports = data["public_ip"], data["port_base"], data["ports"]
    if not (ip is None or isinstance(ip, str)) or not is_int(base, MIN_PORT_BASE, MAX_PORT_BASE):
        raise MemberRelayError(f"{CONFIG_FILE} has a bad address or port base")
    if not isinstance(ports, dict) or not all(
        is_hex(room) and is_int(port, 1, 65535) for room, port in ports.items()
    ):
        raise MemberRelayError(f"{CONFIG_FILE} has a bad port list")
    return RelayHostConfig(check_public_ip(ip), base, ports)


def update_config(
    state_dir: Path, change: Callable[[RelayHostConfig], RelayHostConfig]
) -> RelayHostConfig:
    """Load, apply `change` and save under one lock, so two writers can't drop each other's.

    Returns the config now stored; nothing is written when `change` changes nothing.

    Raises:
        MemberRelayError: the file is bad, or what `change` raises.
        OSError: it couldn't be written.
    """
    with _UPDATE_LOCK:
        old = load_config(state_dir)
        config = change(old)
        if config != old:
            _save(state_dir, config)
    return config


def _save(state_dir: Path, config: RelayHostConfig) -> None:
    """Write the config (owner-only, atomic)."""
    data = {
        "v": CONFIG_VERSION,
        "public_ip": config.public_ip,
        "port_base": config.port_base,
        "ports": dict(config.ports),
    }
    write_json_atomic(state_dir / CONFIG_FILE, data)


def port_for(
    config: RelayHostConfig, room_id: str, on_rooms: Collection[str]
) -> tuple[RelayHostConfig, int]:
    """The room's port, kept so a router forward stays valid.

    A new room gets the lowest port of the four that no room holds, else one held by a room
    that is no longer relayed (`on_rooms` are the ones that are). Returns the config to save.

    Raises:
        MemberRelayError: all four ports belong to relayed rooms.
    """
    if room_id in config.ports:
        return config, config.ports[room_id]
    span = range(config.port_base, config.port_base + MAX_RELAYED_ROOMS)
    held = set(config.ports.values())
    busy = {port for room, port in config.ports.items() if room in on_rooms}
    free = [p for p in span if p not in held] or [p for p in span if p not in busy]
    if not free:
        raise MemberRelayError("at most 4 rooms can be relayed")
    ports = {room: port for room, port in config.ports.items() if port != free[0]}
    return replace(config, ports={**ports, room_id: free[0]}), free[0]


def pick_address(
    config: RelayHostConfig, port: int, direct_addrs: list[str], loopback: bool
) -> tuple[str, str]:
    """`(bind, public ip)` for a relay: the set address, else a public one the sidecar sees.

    `loopback` is for proofs on one PC: 127.0.0.1 and any free port.

    Raises:
        MemberRelayError: there is no address to tell members.
    """
    if loopback:
        return f"{LOOPBACK_IP}:0", LOOPBACK_IP
    ip = config.public_ip or next(iter(_global_ipv4(direct_addrs)), None)
    if ip is None:
        raise MemberRelayError("set this PC's public address first")
    return f"0.0.0.0:{port}", ip


def _global_ipv4(direct_addrs: list[str]) -> list[str]:
    """The internet-wide IPv4 addresses among `ip:port` texts, sorted so the choice is stable."""
    found = set()
    for text in direct_addrs:
        try:
            ip = ipaddress.IPv4Address(text.rsplit(":", 1)[0])
        except ValueError:
            continue
        if ip.is_global:
            found.add(ip)
    return [str(ip) for ip in sorted(found)]
