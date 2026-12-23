"""Public API of signal_console.server.remote: the phone door, a second listener, off by default.

It binds 127.0.0.1:8791 only while .state/remote.json is valid, has its own
guard (Host, Tailscale identity, Origin, a header token, lockout) and its own
short route list, and is meant to be reached through `tailscale serve` on
HTTPS 8443, never Funnel. The local server and its guard don't change.
"""

from signal_console.server.remote.access import (
    MAX_PHONE_SESSIONS,
    PHONE_KEY,
    PHONE_SESSION_MAX_AGE_S,
    PhoneAccess,
)
from signal_console.server.remote.app import (
    LOCAL_ONLY,
    PHONE_ONLY,
    REMOTE_ALLOWED,
    build_phone_app,
    route_names,
)
from signal_console.server.remote.door import PhoneDoor
from signal_console.server.remote.guard import DEVICE_TOKEN_HEADER, IDENTITY_HEADER
from signal_console.server.remote.handlers import REMOTE_ACTIONS, remote_state
from signal_console.server.remote.local_route import add_phone_local_route

__all__ = [
    "DEVICE_TOKEN_HEADER",
    "IDENTITY_HEADER",
    "LOCAL_ONLY",
    "MAX_PHONE_SESSIONS",
    "PHONE_KEY",
    "PHONE_ONLY",
    "PHONE_SESSION_MAX_AGE_S",
    "REMOTE_ACTIONS",
    "REMOTE_ALLOWED",
    "PhoneAccess",
    "PhoneDoor",
    "add_phone_local_route",
    "build_phone_app",
    "remote_state",
    "route_names",
]
