"""Public API of signal_console.server.routes.controls: the agent, look, away and model routes.

The registry finds the routes through each module's ROUTES; only the send-body
parser the phone door reuses and the throttled-mode handlers the desktop door
shares are exported.
"""

from signal_console.server.routes.controls.agents import agent_send_request
from signal_console.server.routes.controls.throttled_mode import (
    get_throttled_mode,
    post_throttled_mode,
)

__all__ = ["agent_send_request", "get_throttled_mode", "post_throttled_mode"]
