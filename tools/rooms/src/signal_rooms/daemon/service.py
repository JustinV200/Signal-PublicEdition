"""RoomsService: what the daemon's routes do (contract 3.7), with the sidecar behind an interface.

`status` reports this install; `hello` dials a peer through the sidecar and returns only a
*verified* profile; `peers` verifies every peer the sidecar has seen; `reload` re-reads the
profile and relays and restarts the sidecar so its hello is re-signed. The sidecar is untrusted
for content: whatever it returns is checked here (the node id it reports, then the hello).
"""

import base64
import binascii
import ipaddress
from collections.abc import Callable
from pathlib import Path
from typing import Any

from signal_rooms.hello import HelloError, PeerProfile, verify_hello
from signal_rooms.identity import (
    LoadedIdentity,
    ProfileError,
    fingerprint,
    load_profile,
)
from signal_rooms.relays import RelayConfigError, check_relay_url, load_relays
from signal_rooms.sidecar import SidecarError, SidecarLink

NODE_ID_CHARS = 64
HEX_DIGITS = frozenset("0123456789abcdef")
MAX_ADDRS = 16
MAX_PORT = 65535
HELLO_FIELDS = {"node_id", "relay_url", "addrs"}
# What a route says for an OSError: its own text holds local paths.
SAVE_FAILED = "Signal couldn't save that. Try again."


class ServiceError(Exception):
    """A request was refused: a bad field, no sidecar, a failed hello. The message is for people."""


class RoomsService:
    """The daemon's operations. Blocking: the server runs each call on a worker thread."""

    def __init__(
        self,
        identity: LoadedIdentity,
        state_dir: Path,
        link: Callable[[], SidecarLink | None],
        supervisor_info: Callable[[], dict],
        restart: Callable[[], None] = lambda: None,
    ) -> None:
        """Args:
        identity: The loaded install identity.
        state_dir: Where profile.json and relays.json live.
        link: The live sidecar link, or None while it isn't running.
        supervisor_info: `{"restarts": int, "relay_only": bool}` from the supervisor.
        restart: Restarts the sidecar (after a reload).
        """
        self._identity = identity
        self._state_dir = state_dir
        self._link = link
        self._supervisor_info = supervisor_info
        self._restart = restart

    def status(self) -> dict:
        """This install: node id, fingerprint, names, relays and the sidecar's state."""
        profile, relays = self._profile_and_relays()
        info = self._supervisor_info()
        sidecar: dict[str, Any] = {
            "running": False,
            "restarts": info["restarts"],
            "home_relay": None,
            "direct_addrs": [],
        }
        relay_only = info["relay_only"]
        link = self._link()
        if link is not None:
            try:
                reply = link.status()
            except SidecarError:
                reply = None
            if reply is not None:
                sidecar.update(
                    running=reply["started"],
                    home_relay=reply.get("home_relay"),
                    direct_addrs=reply["direct_addrs"],
                )
                relay_only = reply["relay_only"]
        return {
            "node_id": self._identity.endpoint_id,
            "fingerprint": fingerprint(bytes.fromhex(self._identity.identity_public_key)),
            "display_name": profile.display_name,
            "machine_name": profile.machine_name,
            "relays": relays.to_json(),
            "relay_only": relay_only,
            "sidecar": sidecar,
        }

    def hello(self, body: dict[str, Any]) -> dict:
        """Dial a peer and return its verified profile.

        Raises:
            ServiceError: A bad field, no sidecar, the sidecar failed, the peer that answered
                isn't the node asked for, or its hello didn't verify.
        """
        node_id, relay_url, addrs = self._hello_request(body)
        try:
            reply = self._need_link().hello(node_id, relay_url, addrs)
        except SidecarError as error:
            raise ServiceError(f"the hello failed: {error}") from None
        if reply["remote_node_id"].lower() != node_id:
            raise ServiceError("the node that answered isn't the one asked for")
        peer = _verified(reply["hello"], node_id)
        return {
            "peer": peer.to_json(),
            "path": reply["path"],
            "rtt_ms": reply["rtt_ms"],
            "kx": reply["kx"],
        }

    def peers(self) -> dict:
        """Every peer the sidecar has seen: verified with its profile, or with why not."""
        try:
            seen = self._need_link().peers()
        except SidecarError as error:
            raise ServiceError(f"couldn't list peers: {error}") from None
        entries = []
        for item in seen:
            entry: dict[str, Any] = {k: item[k] for k in ("node_id", "seen_at", "path", "kx")}
            try:
                entry.update(
                    verified=True, peer=_verified(item["hello"], item["node_id"]).to_json()
                )
            except ServiceError as error:
                entry.update(verified=False, error=str(error))
            entries.append(entry)
        return {"peers": entries}

    def reload(self) -> dict:
        """Check the profile and relays still load, then restart the sidecar to re-sign.

        Raises:
            ServiceError: profile.json or relays.json is invalid (the sidecar keeps running).
        """
        self._profile_and_relays()
        self._restart()
        return {"ok": True}

    def _profile_and_relays(self):
        try:
            return load_profile(self._state_dir), load_relays(self._state_dir)
        except (ProfileError, RelayConfigError) as error:
            raise ServiceError(str(error)) from None

    def _need_link(self) -> SidecarLink:
        link = self._link()
        if link is None:
            raise ServiceError("the sidecar isn't running")
        return link

    def _hello_request(self, body: dict[str, Any]) -> tuple[str, str | None, list[str]]:
        """Validate a /hello body: (node id lowercased, relay url or None, addrs)."""
        if not set(body) <= HELLO_FIELDS:
            raise ServiceError("hello takes only node_id, relay_url and addrs")
        node_id = body.get("node_id")
        if not isinstance(node_id, str) or len(node_id) != NODE_ID_CHARS:
            raise ServiceError("node_id must be 64 hex characters")
        node_id = node_id.lower()
        if not set(node_id) <= HEX_DIGITS:
            raise ServiceError("node_id must be 64 hex characters")
        if node_id == self._identity.endpoint_id:
            raise ServiceError("that's this install's own node id")
        relay_url = body.get("relay_url")
        if relay_url is not None:
            try:
                check_relay_url(relay_url if isinstance(relay_url, str) else "")
            except RelayConfigError as error:
                raise ServiceError(str(error)) from None
        addrs = body.get("addrs")
        if addrs is None:
            addrs = []
        if not isinstance(addrs, list) or len(addrs) > MAX_ADDRS:
            raise ServiceError(f"addrs must be a list of at most {MAX_ADDRS} ip:port texts")
        for addr in addrs:
            _check_addr(addr)
        return node_id, relay_url, addrs


def _check_addr(addr: object) -> None:
    host, _, port = addr.rpartition(":") if isinstance(addr, str) else ("", "", "")
    try:
        ipaddress.ip_address(host.strip("[]"))
        valid_port = 0 < int(port) <= MAX_PORT
    except ValueError:
        valid_port = False
    if not valid_port:
        raise ServiceError("each addr must look like 1.2.3.4:5678")


def _verified(hello_b64: str, node_id: str) -> PeerProfile:
    """Decode and verify a peer's hello against the node id the link authenticated."""
    try:
        return verify_hello(base64.b64decode(hello_b64, validate=True), node_id)
    except (binascii.Error, ValueError, HelloError) as error:
        raise ServiceError(f"hello didn't verify: {error}") from None
