"""DaemonClient: the blocking stdlib client the CLI uses to reach the rooms daemon.

Reads daemon.json for the port and token, sends one POST per call and returns the JSON reply.
Every failure, including "the daemon isn't running", is a DaemonError with a message for a
person. Modelled on tools/analysis-chamber's daemon/client.py.
"""

import http.client
import json
from pathlib import Path
from typing import Any

from signal_rooms.daemon.state_file import LOOPBACK_HOST, STATE_FILE_NAME, read_state

QUICK_TIMEOUT_S = 10.0
# A hello waits on the sidecar's 30 s network timeout.
HELLO_TIMEOUT_S = 60.0
NOT_RUNNING_HINT = "start it with `rooms daemon`"


class DaemonError(Exception):
    """The daemon isn't running, refused the request, or the call failed."""


class DaemonNotRunningError(DaemonError):
    """No daemon.json, or nothing listens on its port: the daemon isn't running."""


class DaemonClient:
    """Calls the daemon's routes. Each method returns the reply dict."""

    def __init__(self, state_dir: Path, *, console: bool = False) -> None:
        """Args:
        state_dir: The state folder holding daemon.json.
        console: Use the console token (what console-only routes need) instead of the CLI's.
        """
        self._state_dir = state_dir
        self._console = console

    def status(self) -> dict[str, Any]:
        """This install's status: identity, relays and the sidecar."""
        return self.call("/status", {})

    def hello(
        self, node_id: str, relay_url: str | None = None, addrs: list[str] | None = None
    ) -> dict[str, Any]:
        """Dial a peer by node id and return its verified profile, path, rtt and kx."""
        body = {"node_id": node_id, "relay_url": relay_url, "addrs": addrs or []}
        return self.call("/hello", body, HELLO_TIMEOUT_S)

    def peers(self) -> dict[str, Any]:
        """The peers that greeted us, each verified or with the reason it isn't."""
        return self.call("/peers", {})

    def reload(self) -> dict[str, Any]:
        """Re-read the profile and relays and restart the sidecar with a fresh hello."""
        return self.call("/reload", {})

    def call(
        self, path: str, body: dict[str, Any], timeout_s: float = QUICK_TIMEOUT_S
    ) -> dict[str, Any]:
        """Send one request to any route and return its JSON reply (feature CLIs use this).

        Raises:
            DaemonError: Not running (DaemonNotRunningError), connection dropped, timeout,
                or an error reply.
        """
        state = read_state(self._state_dir)
        if state is None:
            raise DaemonNotRunningError(
                f"the rooms daemon isn't running (no {STATE_FILE_NAME}); {NOT_RUNNING_HINT}"
            )
        token = state.console_token if self._console else state.token
        connection = http.client.HTTPConnection(LOOPBACK_HOST, state.port, timeout=timeout_s)
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        try:
            connection.request("POST", path, json.dumps(body).encode("utf-8"), headers)
            response = connection.getresponse()
            raw = response.read()
        except ConnectionRefusedError as error:
            raise DaemonNotRunningError(
                f"the rooms daemon isn't running; {NOT_RUNNING_HINT}"
            ) from error
        except http.client.RemoteDisconnected as error:
            raise DaemonError(
                "the daemon closed the connection (stale daemon.json token?)"
            ) from error
        except (OSError, http.client.HTTPException) as error:
            raise DaemonError(f"daemon call {path} failed: {error}") from error
        finally:
            connection.close()
        return _parse_reply(path, response.status, raw)


def _parse_reply(path: str, status: int, raw: bytes) -> dict[str, Any]:
    try:
        reply = json.loads(raw)
    except ValueError as error:
        raise DaemonError(f"daemon call {path} returned non-JSON (HTTP {status})") from error
    if status != http.client.OK or not isinstance(reply, dict):
        message = reply.get("error") if isinstance(reply, dict) else None
        raise DaemonError(message or f"daemon call {path} failed (HTTP {status})")
    return reply
