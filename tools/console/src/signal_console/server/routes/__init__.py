"""Public API of signal_console.server.routes: the console's HTTP routes and their registry.

Every module here declares ROUTES (registry.py); the local app and the phone
door are both built from `route_specs()`. The other names are helpers the
phone door shares.
"""

from signal_console.server.routes.api import run_action
from signal_console.server.routes.controls import agent_send_request
from signal_console.server.routes.json_body import bad_request, read_json_object
from signal_console.server.routes.page_look import page_with_look
from signal_console.server.routes.registry import (
    LOCAL,
    REMOTE,
    Handler,
    Route,
    RouteRegistryError,
    RouteSpec,
    discover_routes,
    local_only_routes,
    remote_routes,
    route_specs,
)
from signal_console.server.routes.static import add_static_routes, file_in_dist
from signal_console.server.routes.stream import stream_events

__all__ = [
    "LOCAL",
    "REMOTE",
    "Handler",
    "Route",
    "RouteRegistryError",
    "RouteSpec",
    "add_static_routes",
    "agent_send_request",
    "bad_request",
    "discover_routes",
    "file_in_dist",
    "local_only_routes",
    "page_with_look",
    "read_json_object",
    "remote_routes",
    "route_specs",
    "run_action",
    "stream_events",
]
