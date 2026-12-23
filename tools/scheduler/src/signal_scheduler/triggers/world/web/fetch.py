"""fetch_page: GET a public https page, checking every hop's real address.

Each hop: check the URL (address.check_url), resolve its host, refuse it if any address
the name resolves to is not public, connect to one of the checked addresses (the request
is pinned to it, so a second DNS answer can't switch it), then refuse the reply unless
the address the socket actually connected to is that same checked address (DNS
rebinding). A redirect is followed only through the same checks, at most MAX_REDIRECTS
times. The whole fetch has one deadline and the body a size cap.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin

from signal_scheduler.triggers.world.common import WorldError
from signal_scheduler.triggers.world.web.address import (
    HTTPS_PORT,
    WebRefused,
    check_url,
    is_public_address,
    same_address,
)

MAX_REDIRECTS = 5
MAX_PAGE_BYTES = 2_000_000
FETCH_TIMEOUT_S = 20.0
REDIRECT_STATUSES = {301, 302, 303, 307, 308}
OK_STATUS = 200


@dataclass(frozen=True)
class Target:
    """One request to make, pinned to an address already checked.

    Attributes:
        host: The name for TLS (SNI and the certificate check) and the Host header.
        address: The checked IP address to connect to.
        port: The port (443).
        path: The path and query.
        deadline: time.monotonic() value the request must finish by.
        max_bytes: Refuse a body longer than this.
    """

    host: str
    address: str
    port: int
    path: str
    deadline: float
    max_bytes: int


@dataclass(frozen=True)
class Response:
    """One reply.

    Attributes:
        status: The HTTP status.
        location: The Location header, or None.
        content_type: The Content-Type header ("" if none).
        body: The body (at most the target's max_bytes).
        peer: The IP address the socket was connected to.
    """

    status: int
    location: str | None
    content_type: str
    body: bytes
    peer: str


@dataclass(frozen=True)
class WebNet:
    """The fetcher's network parts; tests pass fakes.

    Attributes:
        resolve: (host, port) -> every address the name resolves to.
        request: Makes one pinned request (raises WorldError when it can't).
        clock: Monotonic seconds, for the deadline.
    """

    resolve: Callable[[str, int], list[str]]
    request: Callable[[Target], Response]
    clock: Callable[[], float] = time.monotonic


def fetch_page(url: str, net: WebNet) -> tuple[str, Response]:
    """Fetch `url`, following checked redirects.

    Returns:
        (the final URL, its 200 reply).

    Raises:
        WebRefused: A URL, address, redirect, size or time the trigger won't accept.
        WorldError: The page couldn't be fetched or didn't answer 200.
    """
    deadline = net.clock() + FETCH_TIMEOUT_S
    for _hop in range(MAX_REDIRECTS + 1):
        target = check_url(url)
        address = _checked_address(target.host, net)
        response = net.request(
            Target(target.host, address, HTTPS_PORT, target.path, deadline, MAX_PAGE_BYTES)
        )
        _check_reply(response, address, deadline, net)
        if response.status in REDIRECT_STATUSES:
            if not response.location:
                raise WorldError(f"the page redirected ({response.status}) with no Location")
            url = urljoin(url, response.location)
            continue
        if response.status != OK_STATUS:
            raise WorldError(f"the page answered HTTP {response.status}")
        return url, response
    raise WebRefused(f"the page redirected more than {MAX_REDIRECTS} times")


def _checked_address(host: str, net: WebNet) -> str:
    """The address to connect to: the literal itself, or the name's first address once
    every address it resolves to is public."""
    if is_public_address(host):
        return host
    try:
        addresses = net.resolve(host, HTTPS_PORT)
    except OSError as error:
        raise WorldError(f"couldn't look up {host}: {error}") from error
    if not addresses:
        raise WorldError(f"{host} has no address")
    if not all(is_public_address(address) for address in addresses):
        raise WebRefused(f"{host} resolves to a private or local address")
    return addresses[0]


def _check_reply(response: Response, address: str, deadline: float, net: WebNet) -> None:
    if not same_address(response.peer, address) or not is_public_address(response.peer):
        raise WebRefused("the connection reached a different address than the one checked")
    if len(response.body) > MAX_PAGE_BYTES:
        raise WebRefused(f"the page is over {MAX_PAGE_BYTES:,} bytes")
    if net.clock() > deadline:
        raise WebRefused(f"the page took over {FETCH_TIMEOUT_S:g} s")
