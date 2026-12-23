"""An offer: the url and cert of a member's relay, as it travels between members.

Part of member_relay/. An offer is peer data, so it is parsed strictly.

Known limit: a member can point the others at an ip and port that isn't theirs. The TLS pin
makes that a failed handshake, and only fellow members can do it.

TODO: urls are IPv4 literals only. A DNS name must never be pinned (n0's relays, pkarr and DoH
are DNS names), and iroh-relay 1.7.0 can't check TLS for a bracketed IPv6 host.
"""

import base64
import ipaddress
from dataclasses import dataclass
from urllib.parse import urlsplit

from signal_rooms.checks import CheckError, decode_b64
from signal_rooms.member_relay.config import MemberRelayError

MAX_URL_CHARS = 256
MAX_CERT_BYTES = 1536


@dataclass(frozen=True)
class Offer:
    """A relay's url (`https://<ipv4>:<port>`) and the DER cert it presents."""

    url: str
    cert: bytes

    def to_json(self) -> dict[str, str]:
        """The wire and file shape."""
        return {"url": self.url, "cert": base64.b64encode(self.cert).decode("ascii")}


def parse_offer(value: object, allow_loopback: bool) -> Offer:
    """Check another member's offer.

    Raises:
        MemberRelayError: wrong shape, url or cert.
    """
    if not isinstance(value, dict) or set(value) != {"url", "cert"}:
        raise MemberRelayError("an offer is a url and a cert")
    _check_url(value["url"], allow_loopback)
    try:
        cert = decode_b64(value["cert"])
    except CheckError:
        raise MemberRelayError("the offer's cert isn't base64") from None
    if not 1 <= len(cert) <= MAX_CERT_BYTES:
        raise MemberRelayError(f"the offer's cert must be 1 to {MAX_CERT_BYTES} bytes")
    return Offer(value["url"], cert)


def _check_url(url: object, allow_loopback: bool) -> None:
    """Raise MemberRelayError unless `url` is exactly `https://<usable ipv4>:<port>`."""
    bad = MemberRelayError("an offer's url must be https://<ip>:<port>")
    if not isinstance(url, str) or len(url) > MAX_URL_CHARS:
        raise bad
    try:
        parts = urlsplit(url)
        ip = ipaddress.IPv4Address(parts.hostname or "")
        port = parts.port
    except ValueError:
        raise bad from None
    # One spelling only, which rules out a path, user info and a missing port at once.
    if not port or url != f"https://{ip}:{port}":
        raise bad
    refused = ip.is_unspecified or ip.is_multicast or ip.is_link_local or ip.is_reserved
    if refused or (ip.is_loopback and not allow_loopback):
        raise MemberRelayError("the offer's address isn't usable")
