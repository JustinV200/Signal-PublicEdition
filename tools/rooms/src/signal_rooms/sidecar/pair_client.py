"""The rendezvous half of the sidecar client: open, dial and close a pairing endpoint.

`PairLink` is the small interface the pairing code uses (tests fake it); `PairCalls` is a mixin
for `HttpSidecarLink` that implements it over the sidecar's `/v1/rendezvous/*` routes. A
rendezvous is a short-lived second endpoint whose key the caller gives; strangers who know the
code reach it with no admission, and their requests arrive in `inbox_next` tagged `via: "pair"`.
"""

from collections.abc import Callable
from typing import Any, Protocol

from signal_rooms.sidecar.client_checks import (
    HTTP_SLACK_S,
    PATHS,
    QUICK_TIMEOUT_S,
    SEND_TIMEOUT_MS,
    SidecarError,
    check_choice,
    checked,
    decode_frame,
    encode_frame,
)

# Limits of the sidecar's rendezvous routes.
MAX_PAIR_FRAME_BYTES = 32 * 1024
MAX_TTL_S = 86400
KEY_BYTES = 32


class PairLink(Protocol):
    """The sidecar's pairing transport."""

    def rendezvous_open(self, secret_key: bytes, ttl_s: int) -> dict: ...

    def rendezvous_dial(
        self,
        node_id: str,
        frame: bytes,
        relay_url: str | None = None,
        addrs: list[str] | None = None,
        timeout_ms: int = SEND_TIMEOUT_MS,
    ) -> dict: ...

    def rendezvous_close(self, node_id: str) -> bool: ...


class PairCalls:
    """Mixin: the rendezvous calls, over `self._call(method, path, body, timeout_s)`."""

    _call: Callable[[str, str, dict | None, float], dict]

    def rendezvous_open(self, secret_key: bytes, ttl_s: int) -> dict:
        """Open a rendezvous endpoint bound to `secret_key`; returns its id and addresses.

        Returns `{"node_id": str, "direct_addrs": list[str]}`. The key goes to the sidecar as
        lowercase hex and is never logged. Raises ValueError (before any call) unless the key
        is 32 bytes and 1 <= ttl_s <= 86400; SidecarError 409 for a duplicate key or when 16
        are already open.
        """
        if not isinstance(secret_key, bytes) or len(secret_key) != KEY_BYTES:
            raise ValueError(f"secret_key must be {KEY_BYTES} bytes")
        if not isinstance(ttl_s, int) or isinstance(ttl_s, bool) or not 1 <= ttl_s <= MAX_TTL_S:
            raise ValueError(f"ttl_s must be 1..={MAX_TTL_S}")
        body = {"secret_key": secret_key.hex(), "ttl_s": ttl_s}
        reply = self._call("POST", "/v1/rendezvous/open", body, QUICK_TIMEOUT_S)
        checked(reply, {"node_id": str, "direct_addrs": list})
        if not all(isinstance(addr, str) for addr in reply["direct_addrs"]):
            raise SidecarError("sidecar reply has a bad direct_addrs list")
        return {"node_id": reply["node_id"], "direct_addrs": reply["direct_addrs"]}

    def rendezvous_dial(
        self,
        node_id: str,
        frame: bytes,
        relay_url: str | None = None,
        addrs: list[str] | None = None,
        timeout_ms: int = SEND_TIMEOUT_MS,
    ) -> dict:
        """Send one frame to a rendezvous from the main endpoint; returns the peer's reply.

        Returns `{"frame": bytes, "path", "kx"}`. A fresh link per call. Raises ValueError for
        a frame outside 1..=32768 bytes; SidecarError 502 when the rendezvous can't be reached.
        """
        if not isinstance(frame, bytes) or not 1 <= len(frame) <= MAX_PAIR_FRAME_BYTES:
            raise ValueError(f"frame must be 1..={MAX_PAIR_FRAME_BYTES} bytes")
        body: dict[str, Any] = {
            "node_id": node_id,
            "frame": encode_frame(frame),
            "timeout_ms": timeout_ms,
        }
        if relay_url is not None:
            body["relay_url"] = relay_url
        if addrs is not None:
            body["addrs"] = addrs
        timeout_s = timeout_ms / 1000 + HTTP_SLACK_S
        reply = self._call("POST", "/v1/rendezvous/dial", body, timeout_s)
        checked(reply, {"frame": str, "path": str, "kx": str})
        check_choice(reply["path"], PATHS, "path")
        return {"frame": decode_frame(reply["frame"]), "path": reply["path"], "kx": reply["kx"]}

    def rendezvous_close(self, node_id: str) -> bool:
        """Close a rendezvous; False when it wasn't open."""
        body = {"node_id": node_id}
        reply = self._call("POST", "/v1/rendezvous/close", body, QUICK_TIMEOUT_S)
        return checked(reply, {"closed": bool})["closed"]
