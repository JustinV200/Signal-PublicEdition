"""A fake network of sidecar links: two installs swap hellos in memory, no sidecar needed.

Shapes follow the sidecar contract (3.3) exactly, so the service sees what the real client
returns. The message methods (send, inbox_next, inbox_reply, admit, links) behave like the real
inbox and are safe to call from several threads.
"""

import base64
import itertools
import queue
import threading
from dataclasses import dataclass, field
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from signal_rooms.hello import build_hello
from signal_rooms.identity import LoadedIdentity, Profile, create_identity, save_profile
from signal_rooms.sidecar import MAX_FRAME_BYTES, MAX_PAIR_FRAME_BYTES, SidecarError

KX = "X25519MLKEM768"
INBOX_CAPACITY = 256


def _check_frame(frame: bytes) -> None:
    if not isinstance(frame, bytes) or not 1 <= len(frame) <= MAX_FRAME_BYTES:
        raise ValueError(f"frame must be 1..={MAX_FRAME_BYTES} bytes")


def rendezvous_id(secret_key: bytes) -> str:
    """The node id a rendezvous key gives: its Ed25519 public key as lowercase hex."""
    public = Ed25519PrivateKey.from_private_bytes(secret_key).public_key()
    return public.public_bytes(Encoding.Raw, PublicFormat.Raw).hex()


@dataclass
class FakeLink:
    """One install's end of the fake network."""

    node_id: str
    hello_b64: str
    network: "FakeNetwork"
    seen: dict[str, dict] = field(default_factory=dict)
    # Set to make this link report a different remote node id (a lying sidecar).
    lie_about_remote: str | None = None
    # Message transport state: requests for us, who may send them, who may fetch our hello.
    inbox: queue.Queue = field(default_factory=lambda: queue.Queue(INBOX_CAPACITY))
    admitted: set[str] = field(default_factory=set)
    hello_open: bool = True
    sent_to: set[str] = field(default_factory=set)

    def status(self) -> dict:
        return {
            "started": True,
            "node_id": self.node_id,
            "home_relay": None,
            "direct_addrs": [],
            "relay_only": False,
        }

    def hello(self, node_id: str, relay_url: str | None, addrs: list[str]) -> dict:
        target = self.network.links.get(node_id)
        if target is None:
            raise SidecarError("no such node", 502)
        if not (target.hello_open or self.node_id in target.admitted):
            raise SidecarError("hello exchange failed: connection closed", 502)
        target.seen[self.node_id] = {
            "node_id": self.node_id,
            "hello": self.hello_b64,
            "seen_at": 1,
            "path": "direct",
            "kx": KX,
        }
        return {
            "remote_node_id": self.lie_about_remote or target.node_id,
            "hello": target.hello_b64,
            "rtt_ms": 1,
            "path": "direct",
            "kx": KX,
        }

    def peers(self) -> list[dict]:
        return list(self.seen.values())

    def send(
        self,
        node_id: str,
        frame: bytes,
        relay_url: str | None = None,
        addrs: list[str] | None = None,
        timeout_ms: int = 15000,
    ) -> dict:
        _check_frame(frame)
        target = self.network.links.get(node_id)
        if target is None:
            raise SidecarError("couldn't connect to peer: no such node", 502)
        if self.node_id not in target.admitted:
            raise SidecarError("peer refused: not admitted", 502)
        self.sent_to.add(node_id)
        return self._request(target, frame, timeout_ms, "msg", None)

    def _request(
        self, target: "FakeLink", frame: bytes, timeout_ms: int, via: str, rendezvous: str | None
    ) -> dict:
        """Queue `frame` on `target`'s inbox and wait for its reply (shared by send and dial)."""
        net = self.network
        request_id = next(net.ids)
        replies: queue.Queue = queue.Queue(1)
        with net.lock:
            net.pending[request_id] = replies
        item = {
            "id": request_id,
            "node_id": self.node_id,
            "frame": frame,
            "path": "direct",
            "via": via,
            "rendezvous": rendezvous,
        }
        try:
            target.inbox.put_nowait(item)
        except queue.Full:
            with net.lock:
                net.pending.pop(request_id, None)
            raise SidecarError("peer is busy: inbox full", 502) from None
        try:
            reply = replies.get(timeout=timeout_ms / 1000)
        except queue.Empty:
            raise SidecarError("send timed out", 502) from None
        finally:
            with net.lock:
                net.pending.pop(request_id, None)
        return {"frame": reply, "path": "direct", "kx": KX}

    def inbox_next(self, wait_ms: int = 25000) -> dict | None:
        try:
            return self.inbox.get(timeout=wait_ms / 1000)
        except queue.Empty:
            return None

    def inbox_reply(self, id: int, frame: bytes) -> None:
        _check_frame(frame)
        with self.network.lock:
            replies = self.network.pending.pop(id, None)
        if replies is None:
            raise SidecarError("sidecar refused /v1/inbox/reply: unknown or expired inbox id", 409)
        replies.put(frame)

    def rendezvous_open(self, secret_key: bytes, ttl_s: int) -> dict:
        if not isinstance(secret_key, bytes) or len(secret_key) != 32 or not 1 <= ttl_s <= 86400:
            raise ValueError("secret_key must be 32 bytes and ttl_s 1..=86400")
        node_id = rendezvous_id(secret_key)
        if node_id in self.network.rendezvous:
            raise SidecarError("sidecar refused /v1/rendezvous/open: rendezvous already open", 409)
        self.network.rendezvous[node_id] = self
        return {"node_id": node_id, "direct_addrs": []}

    def rendezvous_dial(
        self,
        node_id: str,
        frame: bytes,
        relay_url: str | None = None,
        addrs: list[str] | None = None,
        timeout_ms: int = 15000,
    ) -> dict:
        if not isinstance(frame, bytes) or not 1 <= len(frame) <= MAX_PAIR_FRAME_BYTES:
            raise ValueError(f"frame must be 1..={MAX_PAIR_FRAME_BYTES} bytes")
        target = self.network.rendezvous.get(node_id)
        if target is None:
            raise SidecarError("couldn't reach the rendezvous: no such rendezvous", 502)
        # No admission check: strangers who know the code are the point.
        return self._request(target, frame, timeout_ms, "pair", node_id)

    def rendezvous_close(self, node_id: str) -> bool:
        return self.network.rendezvous.pop(node_id, None) is not None

    def admit(self, node_ids: list[str], hello_open: bool) -> int:
        self.admitted = set(node_ids)
        self.hello_open = hello_open
        return len(self.admitted)

    def links(self) -> list[dict]:
        return [
            {"node_id": node, "path": "direct", "rtt_ms": 1, "dir": "out", "idle_s": 0}
            for node in sorted(self.sent_to)
        ]


@dataclass
class FakeNetwork:
    """Node id -> link."""

    links: dict[str, FakeLink] = field(default_factory=dict)
    # Request id -> the queue its sender waits on for the reply.
    pending: dict[int, queue.Queue] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)
    # Open rendezvous id -> the link that opened it.
    rendezvous: dict[str, FakeLink] = field(default_factory=dict)
    ids: "itertools.count[int]" = field(default_factory=lambda: itertools.count(1))


@dataclass
class Install:
    """A made-up install: its identity, state dir and fake link."""

    identity: LoadedIdentity
    state_dir: Path
    link: FakeLink


def make_install(network: FakeNetwork, root: Path, name: str) -> Install:
    """Create a real identity and profile under `root/name` and plug it into `network`."""
    state_dir = root / name
    identity = create_identity(state_dir)
    profile = Profile(name, f"{name}-PC")
    save_profile(state_dir, profile)
    hello = base64.b64encode(build_hello(identity, profile)).decode("ascii")
    link = FakeLink(identity.endpoint_id, hello, network)
    network.links[identity.endpoint_id] = link
    return Install(identity, state_dir, link)
