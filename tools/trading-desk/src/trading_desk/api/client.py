"""ApiClient: the blocking stdlib client the CLI uses to reach the daemon's API.

Copied from analysis-chamber's daemon/client.py and adapted. It reads api.json for the
port and token and sends one request per call. Every failure, including "the daemon isn't
running", is an ApiClientError with a message for a person.
"""

import http.client
import json
from pathlib import Path
from typing import Any
from urllib.parse import quote

from trading_desk.api.state_file import LOOPBACK_HOST, STATE_FILE_NAME, read_state

QUICK_TIMEOUT_S = 10.0
# /books reads every book from Alpaca (a few rate-limited calls each).
BOOKS_TIMEOUT_S = 60.0
NOT_RUNNING_HINT = "start it with `trading-desk run` (or register.ps1 -RunNow)"


class ApiClientError(Exception):
    """The daemon isn't running, refused the request, or the call failed."""


class DaemonNotRunningError(ApiClientError):
    """No api.json, or nothing listens on its port: the daemon isn't running."""


class ApiClient:
    """Calls the daemon's routes. Each method returns the reply dict."""

    def __init__(self, state_dir: Path) -> None:
        """Args:
        state_dir: STATE_DIR, where the daemon writes api.json.
        """
        self._state_dir = state_dir

    def status(self, timeout_s: float = QUICK_TIMEOUT_S) -> dict[str, Any]:
        """The desk's status; `timeout_s` caps the wait (the health check's is short)."""
        return self._call("GET", "/status", timeout_s)

    def books(self) -> dict[str, Any]:
        """Every book's account and open positions."""
        return self._call("GET", "/books", BOOKS_TIMEOUT_S)

    def set_paused(self, is_paused: bool, book: str | None = None) -> dict[str, Any]:
        """Pause or resume one book (or every book when None); returns the new status."""
        action = "pause" if is_paused else "resume"
        path = f"/{action}" if book is None else f"/books/{quote(book, safe='')}/{action}"
        return self._call("POST", path, QUICK_TIMEOUT_S)

    def _call(self, method: str, path: str, timeout_s: float) -> dict[str, Any]:
        """Send one request and return its JSON reply.

        Raises:
            ApiClientError: Not running (DaemonNotRunningError), refused token, timeout,
                or an error reply.
        """
        state = read_state(self._state_dir)
        if state is None:
            raise DaemonNotRunningError(
                f"the trading-desk daemon isn't running (no {STATE_FILE_NAME}); {NOT_RUNNING_HINT}"
            )
        connection = http.client.HTTPConnection(LOOPBACK_HOST, state.port, timeout=timeout_s)
        try:
            connection.request(method, path, headers={"Authorization": f"Bearer {state.token}"})
            response = connection.getresponse()
            raw = response.read()
        except ConnectionRefusedError as error:
            raise DaemonNotRunningError(
                f"the trading-desk daemon isn't running; {NOT_RUNNING_HINT}"
            ) from error
        except (OSError, http.client.HTTPException) as error:
            raise ApiClientError(f"daemon call {path} failed: {error}") from error
        finally:
            connection.close()
        return _parse_reply(path, response.status, raw)


def _parse_reply(path: str, status: int, raw: bytes) -> dict[str, Any]:
    """The reply dict, or ApiClientError with the daemon's error message."""
    if status == http.client.UNAUTHORIZED:
        raise ApiClientError(f"the daemon refused the token ({STATE_FILE_NAME} is stale?)")
    try:
        reply = json.loads(raw)
    except ValueError as error:
        raise ApiClientError(f"daemon call {path} returned non-JSON (HTTP {status})") from error
    if status != http.client.OK or not isinstance(reply, dict):
        message = reply.get("error") if isinstance(reply, dict) else None
        raise ApiClientError(message or f"daemon call {path} failed (HTTP {status})")
    return reply
