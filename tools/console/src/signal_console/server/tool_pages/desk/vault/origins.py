"""Checks a site origin the owner typed, before it reaches `vault dialog`.

Mirrors the vault's `parse_registered_origin` (tools stay standalone, so it is copied, not
imported). The vault checks again; this one gives the page words before any window opens.
"""

import re
from urllib.parse import urlsplit

HTTPS = "https"
DEFAULT_PORT = 443
# One DNS label: letters, digits and inner hyphens, 1-63 chars (the vault's own rule).
_LABEL = r"(?!-)[a-z0-9-]{1,63}(?<!-)"
_HOSTNAME = re.compile(rf"^{_LABEL}(\.{_LABEL})*$")


def _host_of(hostname: str | None) -> str:
    """The lowercase ASCII hostname. Raises ValueError with words for the page."""
    if not hostname:
        raise ValueError("the address has no host")
    if ":" in hostname:
        raise ValueError("IPv6 origins aren't supported")
    if not hostname.isascii():
        raise ValueError("use the punycode form (xn--...)")
    host = hostname.lower()
    if not _HOSTNAME.fullmatch(host):
        raise ValueError(f"{host} isn't a valid host name")
    return host


def canonical_origin(text: str) -> str:
    """`text` as a bare https origin, e.g. `https://github.com` (`:443` dropped).

    Raises:
        ValueError: Not a bare https origin; the message is the words to show.
    """
    stripped = text.strip()
    try:
        parts = urlsplit(stripped)
        port = parts.port
    except ValueError:
        raise ValueError("not a valid URL") from None
    if parts.scheme.lower() != HTTPS:
        raise ValueError("only https origins")
    if "@" in parts.netloc:
        raise ValueError("no user info")
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ValueError("give a bare origin such as https://example.com")
    host = _host_of(parts.hostname)
    if port is None or port == DEFAULT_PORT:
        return f"{HTTPS}://{host}"
    return f"{HTTPS}://{host}:{port}"
