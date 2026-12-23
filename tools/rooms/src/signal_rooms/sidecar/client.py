"""The daemon's client for the iroh sidecar's loopback API (contract 3.2 and 3.3).

One HTTP/1.1 request per connection with the bearer token. Replies cross a trust boundary (the
sidecar is a separate process), so each is type-checked here and a wrong shape is a
SidecarError, never a KeyError further in. `SidecarLink` is the small interface the service
uses, so tests swap in a fake network; `MsgLink` is the message half (send, inbox, admit,
links), and `PairCalls` (pair_client.py) adds the rendezvous routes. Frames are `bytes` here;
base64 exists only on the wire.
"""

import http.client
import json
from pathlib import Path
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
from signal_rooms.sidecar.pair_client import PairCalls
from signal_rooms.sidecar.relay_client import RelayCalls

LOOPBACK_HOST = "127.0.0.1"
# The sidecar's own hello timeout is 30 s; this leaves room for its reply.
HELLO_TIMEOUT_S = 45.0
DIRS = ("in", "out")
# Longest inbox wait of the sidecar (the frame cap and send limits are in client_checks).
MAX_WAIT_MS = 25000


class SidecarLink(Protocol):
    """What the rooms service needs from the sidecar."""

    def status(self) -> dict: ...

    def hello(self, node_id: str, relay_url: str | None, addrs: list[str]) -> dict: ...

    def peers(self) -> list[dict]: ...


class MsgLink(Protocol):
    """The sidecar's message transport: one frame out and its reply, or requests in."""

    def send(
        self,
        node_id: str,
        frame: bytes,
        relay_url: str | None = None,
        addrs: list[str] | None = None,
        timeout_ms: int = SEND_TIMEOUT_MS,
    ) -> dict: ...

    def inbox_next(self, wait_ms: int = MAX_WAIT_MS) -> dict | None: ...

    def inbox_reply(self, id: int, frame: bytes) -> None: ...

    def admit(self, node_ids: list[str], hello_open: bool) -> int: ...

    def links(self) -> list[dict]: ...


class HttpSidecarLink(PairCalls, RelayCalls):
    """The real SidecarLink over the sidecar's loopback port, plus `start`."""

    def __init__(self, port: int, token: str) -> None:
        self._port = port
        self._token = token

    def start(self, body: dict) -> str:
        """Start the endpoint (once per sidecar process); returns its node id."""
        reply = self._call("POST", "/v1/start", body, QUICK_TIMEOUT_S)
        return checked(reply, {"node_id": str})["node_id"]

    def status(self) -> dict:
        """The sidecar's /v1/status reply."""
        reply = self._call("GET", "/v1/status", None, QUICK_TIMEOUT_S)
        checked(reply, {"started": bool, "relay_only": bool, "direct_addrs": list})
        if not all(isinstance(addr, str) for addr in reply["direct_addrs"]):
            raise SidecarError("sidecar reply has a bad direct_addrs list")
        for key in ("node_id", "home_relay"):
            if reply.get(key) is not None and not isinstance(reply[key], str):
                raise SidecarError(f"sidecar reply has a bad {key}")
        return reply

    def hello(self, node_id: str, relay_url: str | None, addrs: list[str]) -> dict:
        """Dial a peer and swap hellos; the reply holds the peer's base64 hello."""
        body: dict[str, Any] = {"node_id": node_id, "addrs": addrs}
        if relay_url is not None:
            body["relay_url"] = relay_url
        reply = self._call("POST", "/v1/hello", body, HELLO_TIMEOUT_S)
        fields = {"remote_node_id": str, "hello": str, "rtt_ms": int, "path": str, "kx": str}
        checked(reply, fields)
        if reply["path"] not in PATHS:
            raise SidecarError("sidecar reply has an unknown path")
        return reply

    def peers(self) -> list[dict]:
        """The peers that have greeted us, newest first."""
        reply = self._call("GET", "/v1/peers", None, QUICK_TIMEOUT_S)
        peers = checked(reply, {"peers": list})["peers"]
        fields = {"node_id": str, "hello": str, "seen_at": int, "path": str, "kx": str}
        for peer in peers:
            if not isinstance(peer, dict):
                raise SidecarError("sidecar reply has a bad peer")
            checked(peer, fields)
        return peers

    def send(
        self,
        node_id: str,
        frame: bytes,
        relay_url: str | None = None,
        addrs: list[str] | None = None,
        timeout_ms: int = SEND_TIMEOUT_MS,
    ) -> dict:
        """Send one request frame; returns `{"frame": bytes, "path", "kx"}`.

        Delivery is at most twice (the sidecar redials once if a reused link was dead), so
        frames must be idempotent. Raises ValueError for a frame outside 1..=MAX_FRAME_BYTES.
        """
        body: dict[str, Any] = {
            "node_id": node_id,
            "frame": encode_frame(frame),
            "timeout_ms": timeout_ms,
        }
        if relay_url is not None:
            body["relay_url"] = relay_url
        if addrs is not None:
            body["addrs"] = addrs
        reply = self._call("POST", "/v1/send", body, timeout_ms / 1000 + HTTP_SLACK_S)
        checked(reply, {"frame": str, "path": str, "kx": str})
        check_choice(reply["path"], PATHS, "path")
        return {"frame": decode_frame(reply["frame"]), "path": reply["path"], "kx": reply["kx"]}

    def inbox_next(self, wait_ms: int = MAX_WAIT_MS) -> dict | None:
        """The next request (`id`, `node_id`, `frame`, `path`, `via`, `rendezvous`), or None.

        `via` is "msg" (an admitted peer) or "pair" (a stranger who reached one of our
        rendezvous endpoints; `rendezvous` is its node id, else None). Consumers must
        dispatch on `via` first: pair items come from strangers, so the pairing code (U12b)
        handles them and the message service (U13a) must ignore them.
        """
        timeout_s = wait_ms / 1000 + HTTP_SLACK_S
        reply = self._call("POST", "/v1/inbox/next", {"wait_ms": wait_ms}, timeout_s)
        if not reply:
            return None
        checked(reply, {"id": int, "node_id": str, "frame": str, "path": str})
        check_choice(reply["path"], PATHS, "path")
        via = reply.get("via", "msg")
        rendezvous = reply.get("rendezvous")
        if via not in ("msg", "pair"):
            raise SidecarError("sidecar reply has an unknown via")
        if (via == "pair") != isinstance(rendezvous, str):
            raise SidecarError("sidecar reply has a bad rendezvous")
        frame = decode_frame(reply["frame"])
        return {**reply, "frame": frame, "via": via, "rendezvous": rendezvous}

    def inbox_reply(self, id: int, frame: bytes) -> None:
        """Answer inbox request `id` (409 SidecarError once it expired, after 30 s)."""
        body = {"id": id, "frame": encode_frame(frame)}
        self._call("POST", "/v1/inbox/reply", body, QUICK_TIMEOUT_S)

    def admit(self, node_ids: list[str], hello_open: bool) -> int:
        """Replace the admitted node ids (and whether anyone may fetch our hello)."""
        body = {"node_ids": node_ids, "hello_open": hello_open}
        reply = self._call("POST", "/v1/admit", body, QUICK_TIMEOUT_S)
        return checked(reply, {"admitted": int})["admitted"]

    def links(self) -> list[dict]:
        """The live message links."""
        reply = self._call("GET", "/v1/links", None, QUICK_TIMEOUT_S)
        links = checked(reply, {"links": list})["links"]
        fields = {"node_id": str, "path": str, "rtt_ms": int, "dir": str, "idle_s": int}
        for link in links:
            if not isinstance(link, dict):
                raise SidecarError("sidecar reply has a bad link")
            checked(link, fields)
            check_choice(link["path"], PATHS, "path")
            check_choice(link["dir"], DIRS, "dir")
        return links

    def _call(self, method: str, path: str, body: dict | None, timeout_s: float) -> dict:
        headers = {"Authorization": f"Bearer {self._token}", "Content-Type": "application/json"}
        payload = None if body is None else json.dumps(body).encode("utf-8")
        connection = http.client.HTTPConnection(LOOPBACK_HOST, self._port, timeout=timeout_s)
        try:
            connection.request(method, path, payload, headers)
            response = connection.getresponse()
            raw = response.read()
        except (OSError, http.client.HTTPException) as error:
            raise SidecarError(f"sidecar call {path} failed: {error}") from None
        finally:
            connection.close()
        try:
            reply = json.loads(raw)
        except ValueError:
            raise SidecarError(f"sidecar call {path} returned non-JSON", response.status) from None
        if not isinstance(reply, dict):
            raise SidecarError(f"sidecar call {path} returned a non-object", response.status)
        if response.status != http.client.OK:
            message = reply.get("error")
            text = message if isinstance(message, str) else f"HTTP {response.status}"
            raise SidecarError(f"sidecar refused {path}: {text}", response.status)
        return reply


def read_sidecar_state(path: Path, pid: int) -> tuple[int, str] | None:
    """(port, token) from sidecar.json, only once it parses completely and belongs to `pid`.

    The sidecar writes the file in place, so a half-written file or the daemon's empty
    placeholder is normal while it starts: that and a stale pid are None.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        port, token, file_pid = data["port"], data["token"], data["pid"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if file_pid != pid or not isinstance(token, str) or not token:
        return None
    if not isinstance(port, int) or isinstance(port, bool) or not 0 < port < 65536:
        return None
    return port, token
