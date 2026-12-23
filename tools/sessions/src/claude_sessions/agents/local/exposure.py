"""Whether the model server also answers on this PC's network addresses.

A bare TCP connect, only ever to addresses this PC's own interfaces hold.
"""

import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit

import psutil

from claude_sessions.agents.local.endpoint import check_endpoint
from claude_sessions.agents.local.fetch import DEFAULT_HTTP_PORT

# A listener on this PC answers at once; Windows takes seconds to give up on a closed port.
CONNECT_TIMEOUT_S = 0.25
FAMILIES = (socket.AF_INET, socket.AF_INET6)


def own_addresses() -> list[str]:
    """This PC's addresses other machines could use (no loopback or link-local ones)."""
    found = []
    for addresses in psutil.net_if_addrs().values():
        for entry in addresses:
            if entry.family not in FAMILIES:
                continue
            address = ipaddress.ip_address(entry.address.partition("%")[0])
            if not (address.is_loopback or address.is_link_local or address.is_unspecified):
                found.append(str(address))
    return found


async def is_open_to_network(url: str) -> bool:
    """Whether url's port answers on one of own_addresses().

    Raises:
        ModelRefused: url isn't an allowed endpoint.
    """
    port = urlsplit(check_endpoint(url)).port or DEFAULT_HTTP_PORT
    return any(await asyncio.gather(*(_answers(host, port) for host in own_addresses())))


async def _answers(host: str, port: int) -> bool:
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(host, port), CONNECT_TIMEOUT_S)
    except OSError:  # Refused, unreachable or too slow (TimeoutError is one).
        return False
    writer.close()
    return True
