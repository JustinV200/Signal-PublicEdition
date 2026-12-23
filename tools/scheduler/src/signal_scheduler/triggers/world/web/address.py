"""Which URLs and addresses a web trigger may reach: https to public addresses only.

`check_url` refuses anything but `https://host[:443]/...` with no user info, and a host
that is a refused address literal or a localhost name. `is_public_address` is the
address rule the fetcher applies to every address a name resolves to, and again to the
address the connection actually reached: no loopback, private, link-local, multicast,
shared (CGNAT), reserved or unspecified address, including one hidden inside an IPv6
form (IPv4-mapped, 6to4, Teredo, NAT64).
"""

import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urlsplit

from signal_scheduler.triggers.world.common import WorldError

MAX_URL_CHARS = 2000
HTTPS_PORT = 443
LOCAL_NAME = "localhost"
NAT64 = ipaddress.ip_network("64:ff9b::/96")

Address = ipaddress.IPv4Address | ipaddress.IPv6Address


class WebRefused(WorldError):
    """A URL, address or redirect the web trigger won't reach; the message says why."""


@dataclass(frozen=True)
class WebTarget:
    """A checked URL's parts.

    Attributes:
        host: The host name or address literal (IDNA ASCII, no brackets).
        path: The path and query to request ("/" at least); the fragment is dropped.
    """

    host: str
    path: str


def check_url(url: object) -> WebTarget:
    """The URL's host and path, if a web trigger may fetch it.

    Raises:
        WebRefused: Not https, user info, another port, no host, a control character, or
            a host that is a refused address or a localhost name.
    """
    if not isinstance(url, str) or not url or len(url) > MAX_URL_CHARS:
        raise WebRefused(f"Give a URL of up to {MAX_URL_CHARS} characters.")
    if any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in url):
        raise WebRefused("A URL can't hold spaces or control characters.")
    parts = urlsplit(url)
    if parts.scheme.lower() != "https":
        raise WebRefused("Only https:// pages can be watched.")
    if parts.username is not None or parts.password is not None:
        raise WebRefused("A watched URL can't hold a user name or password.")
    try:
        port = parts.port
    except ValueError as error:
        raise WebRefused("The URL's port isn't a number.") from error
    if port not in (None, HTTPS_PORT):
        raise WebRefused(f"Only the standard https port ({HTTPS_PORT}) can be watched.")
    host = _ascii_host(parts.hostname)
    bare = host.rstrip(".")  # "localhost." is the same name
    if "%" in bare or not _is_public_host(bare):
        raise WebRefused("That address is private or local; only public pages can be watched.")
    if bare == LOCAL_NAME or bare.endswith("." + LOCAL_NAME):
        raise WebRefused("Local names can't be watched; only public pages.")
    query = f"?{parts.query}" if parts.query else ""
    return WebTarget(host, (parts.path or "/") + query)


def is_public_address(text: str) -> bool:
    """True if `text` is an IP address on the public internet (see the module doc)."""
    address = _parse_address(text)
    if address is None:
        return False
    return all(_is_public(part) for part in [address, *_embedded_ipv4(address)])


def _is_public_host(host: str) -> bool:
    """False for an address literal that isn't public, in any spelling (including the
    short forms `inet_aton` reads, like 127.1 or 0x7f000001); True for a name."""
    if _parse_address(host) is not None:
        return is_public_address(host)
    try:
        legacy = socket.inet_aton(host)
    except OSError:
        return True  # a name, resolved and checked at fetch
    return is_public_address(str(ipaddress.IPv4Address(legacy)))


def same_address(first: str, second: str) -> bool:
    """True if both are the same IP address (in any spelling)."""
    one, other = _parse_address(first), _parse_address(second)
    return one is not None and one == other


def _is_public(address: Address) -> bool:
    refused = (
        address.is_loopback
        or address.is_private
        or address.is_link_local
        or address.is_multicast
        or address.is_reserved
        or address.is_unspecified
    )
    return address.is_global and not refused


def _embedded_ipv4(address: Address) -> list[ipaddress.IPv4Address]:
    """IPv4 addresses an IPv6 form carries (each must be public too)."""
    if not isinstance(address, ipaddress.IPv6Address):
        return []
    found = [address.ipv4_mapped, address.sixtofour, *(address.teredo or ())]
    if address in NAT64:
        found.append(ipaddress.IPv4Address(int(address) & 0xFFFFFFFF))
    return [part for part in found if part is not None]


def _parse_address(text: str) -> Address | None:
    # A zone id ("fe80::1%eth0") only goes with link-local addresses: never public.
    if "%" in text:
        return None
    try:
        return ipaddress.ip_address(text)
    except ValueError:
        return None


def _ascii_host(hostname: str | None) -> str:
    if not hostname:
        raise WebRefused("The URL has no host.")
    try:
        return hostname.encode("idna").decode("ascii").lower()
    except UnicodeError as error:
        raise WebRefused("The URL's host name isn't valid.") from error
