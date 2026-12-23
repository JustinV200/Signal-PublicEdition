"""The member relay half of the sidecar client: run a room's relay and set the routes to others.

`RelayLink` is the small interface the member relay code uses (tests fake it); `RelayCalls` is a
mixin for `HttpSidecarLink` that implements it over the sidecar's `/v1/member_relay/*` routes.
The sidecar README has the wire rules.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from signal_rooms.sidecar.client_checks import (
    QUICK_TIMEOUT_S,
    SidecarError,
    checked,
    encode_frame,
)


@dataclass(frozen=True)
class RelayStart:
    """What `/v1/member_relay/start` needs; the key is left out of `repr`."""

    room_id: str
    bind: str
    public_ip: str
    public_port: int | None
    cert_der: bytes
    key_der: bytes = field(repr=False)
    members: tuple[str, ...]


class RelayLink(Protocol):
    """The sidecar's member relay calls."""

    def relay_start(self, job: RelayStart) -> dict: ...

    def relay_stop(self, room_id: str) -> bool: ...

    def relay_list(self) -> list[dict]: ...

    def relay_used_bytes(self) -> int: ...

    def relay_routes(self, routes: list[dict]) -> int: ...


class RelayCalls:
    """Mixin: the member relay calls, over `self._call(method, path, body, timeout_s)`."""

    _call: Callable[[str, str, dict | None, float], dict]

    def relay_start(self, job: RelayStart) -> dict:
        """Run (or replace) a room's relay; returns `{"relay_url", "local_url"}`.

        Raises SidecarError (409 before start or for a fifth room, 502 when the port is taken).
        """
        body = {
            "room_id": job.room_id,
            "bind": job.bind,
            "public_ip": job.public_ip,
            "public_port": job.public_port,
            "cert_der": encode_frame(job.cert_der),
            "key_der": encode_frame(job.key_der),
            "members": list(job.members),
        }
        reply = self._call("POST", "/v1/member_relay/start", body, QUICK_TIMEOUT_S)
        checked(reply, {"relay_url": str, "local_url": str})
        return {"relay_url": reply["relay_url"], "local_url": reply["local_url"]}

    def relay_stop(self, room_id: str) -> bool:
        """Stop a room's relay; False when it wasn't running."""
        body = {"room_id": room_id}
        reply = self._call("POST", "/v1/member_relay/stop", body, QUICK_TIMEOUT_S)
        return checked(reply, {"stopped": bool})["stopped"]

    def relay_list(self) -> list[dict]:
        """The running relays: `room_id`, `relay_url`, `members` (a count), `clients` (ids)."""
        reply = self._call("GET", "/v1/member_relay/list", None, QUICK_TIMEOUT_S)
        relays = checked(reply, {"relays": list})["relays"]
        fields = {"room_id": str, "relay_url": str, "members": int, "clients": list}
        for relay in relays:
            if not isinstance(relay, dict):
                raise SidecarError("sidecar reply has a bad relay")
            checked(relay, fields)
            if not all(isinstance(node, str) for node in relay["clients"]):
                raise SidecarError("sidecar reply has a bad clients list")
        return relays

    def relay_used_bytes(self) -> int:
        """Bytes all room relays have carried since this sidecar started."""
        reply = self._call("GET", "/v1/member_relay/list", None, QUICK_TIMEOUT_S)
        used = checked(reply, {"used_bytes": int})["used_bytes"]
        if used < 0:
            raise SidecarError("sidecar reply has a bad used_bytes")
        return used

    def relay_routes(self, routes: list[dict]) -> int:
        """Replace every route to other members' relays (and their cert pins).

        Each route is `{"relay_url": str, "cert_der": bytes, "peers": [node ids]}`.
        """
        wire = [
            {
                "relay_url": route["relay_url"],
                "cert_der": encode_frame(route["cert_der"]),
                "peers": list(route["peers"]),
            }
            for route in routes
        ]
        reply = self._call("POST", "/v1/member_relay/routes", {"routes": wire}, QUICK_TIMEOUT_S)
        return checked(reply, {"routes": int})["routes"]
