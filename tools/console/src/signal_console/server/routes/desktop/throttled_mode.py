"""GET and POST /api/desktop/throttled-mode (door: local): the page's throttled-mode routes for
a desktop shell. Bodies and replies are in routes/controls/throttled_mode.py.
"""

from signal_console.server.routes.controls import get_throttled_mode, post_throttled_mode
from signal_console.server.routes.registry import LOCAL, RouteSpec

ROUTES = (
    RouteSpec("GET", "/api/desktop/throttled-mode", get_throttled_mode, LOCAL),
    RouteSpec("POST", "/api/desktop/throttled-mode", post_throttled_mode, LOCAL),
)
