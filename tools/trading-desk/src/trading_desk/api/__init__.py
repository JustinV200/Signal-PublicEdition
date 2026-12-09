"""Public API of trading_desk.api: the daemon's local HTTP API and its client.

The daemon serves it with `serve_api(handlers, STATE_DIR)` (127.0.0.1 only, bearer token
in the owner-only STATE_DIR/api.json); the CLI reaches it with `ApiClient(STATE_DIR)`.
Standard library only, and no import of the daemon: the daemon hands in `ApiHandlers`.
"""

from trading_desk.api.client import ApiClient, ApiClientError, DaemonNotRunningError
from trading_desk.api.routes import ApiHandlers
from trading_desk.api.serve import serve_api
from trading_desk.api.server import ApiServer, start_server
from trading_desk.api.state_file import (
    LOOPBACK_HOST,
    STATE_FILE_NAME,
    ApiState,
    read_state,
    write_state,
)

__all__ = [
    "LOOPBACK_HOST",
    "STATE_FILE_NAME",
    "ApiClient",
    "ApiClientError",
    "ApiHandlers",
    "ApiServer",
    "ApiState",
    "DaemonNotRunningError",
    "read_state",
    "serve_api",
    "start_server",
    "write_state",
]
