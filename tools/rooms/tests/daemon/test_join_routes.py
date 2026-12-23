"""The /join routes: every one that signs or starts a join is console only; reads are open."""

import pytest

from signal_rooms.daemon.api.route_types import ANY_CALLER, CONSOLE_ONLY
from signal_rooms.daemon.api.routes import join, join_host, join_invite

BY_PATH = {route.path: route for route in [*join.ROUTES, *join_host.ROUTES, *join_invite.ROUTES]}
READS = {
    "/join/codes",
    "/join/requests",
    "/join/summary",
    "/join/status",
    "/join/invite/people",
    "/join/invites",
}


@pytest.mark.parametrize("path", sorted(BY_PATH))
def test_signing_join_routes_are_console_only(path):
    """Every signing or joining route needs the console token; reads are open."""
    assert BY_PATH[path].callers == (ANY_CALLER if path in READS else CONSOLE_ONLY)
