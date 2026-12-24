"""The network the move uses: this tailnet, through the `tailscale` command.

`Net` is what door.py and client.py need; `TailscaleNet` is the only one in the package.
"""

import http.client
import json
import socket
import ssl
import subprocess
import tempfile
import time
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from typing import IO, Protocol

from signal_fleet.errors import FleetError, Refused
from signal_fleet.link.child import start_tied
from signal_fleet.proc import run_program

SERVE_PORT = 8480
STATUS_TIMEOUT_S = 30
# `fleet devices` is read by the console, which gives a command 20 s including `uv`'s start.
DEVICES_TIMEOUT_S = 8
ZERO_TIME_PREFIX = "0001-01-01"  # Tailscale's "never" in LastSeen
UNNAMED = "unnamed device"
PUBLISH_TIMEOUT_S = 60  # the first certificate takes a while
POLL_S = 0.5
PHONE_SYSTEMS = ("android", "ios", "tvos")


@dataclass(frozen=True)
class Me:
    """This PC on the tailnet."""

    name: str
    dns_name: str
    login: str
    user_id: int


@dataclass(frozen=True)
class PeerPc:
    """Another PC signed in with the same login."""

    name: str
    dns_name: str
    ip: str
    id: str
    os: str
    online: bool
    last_seen: str


class DevicesUnavailable(FleetError):
    """The device list can't be read; `words` and `fix` are fixed text, never Tailscale's own."""

    def __init__(self, words: str, fix: str) -> None:
        super().__init__(words)
        self.words, self.fix = words, fix


NOT_INSTALLED = DevicesUnavailable(
    "Tailscale isn't installed here.",
    "Install Tailscale, sign in with your login, then Check again.",
)
SIGNED_OUT = DevicesUnavailable(
    "Tailscale is signed out or stopped here.",
    "Open Tailscale and sign in, then Check again.",
)
UNREADABLE = DevicesUnavailable(
    "Tailscale's device list couldn't be read.",
    "Check that Tailscale is running, then Check again.",
)


@dataclass(frozen=True)
class Device:
    """One of the owner's devices on the tailnet, for the Fleet page (never its address or key)."""

    name: str
    os: str
    online: bool
    last_seen: str | None  # None when Tailscale doesn't know
    is_this_pc: bool
    is_phone: bool


class Net(Protocol):
    """The network between the two PCs."""

    def me(self) -> Me: ...
    def my_other_pcs(self) -> list[PeerPc]:
        """Same login, no tags, not a phone; online or with a last-seen time."""

    def publish(self, port: int) -> AbstractContextManager[None]:
        """While open, the other PC reaches 127.0.0.1:`port` on HTTPS 8480."""

    def connect(self, pc: PeerPc, timeout_s: float) -> http.client.HTTPConnection:
        """A connection to `pc`'s port 8480, not yet opened."""


class _PinnedConnection(http.client.HTTPSConnection):
    """Connects to the peer's Tailscale IP, checks the certificate against its DNS name."""

    def __init__(self, pc: PeerPc, timeout_s: float) -> None:
        self._tls = ssl.create_default_context()
        super().__init__(pc.dns_name, SERVE_PORT, timeout=timeout_s, context=self._tls)
        self._ip = pc.ip

    def connect(self) -> None:
        plain = socket.create_connection((self._ip, self.port), self.timeout)
        self.sock = self._tls.wrap_socket(plain, server_hostname=self.host)


class TailscaleNet:
    """`Net` over the installed Tailscale. http.client uses no proxy and follows no redirect."""

    def me(self) -> Me:
        """
        Raises:
            Refused: Tailscale isn't signed in.
            FleetError: it isn't installed or didn't answer.
        """
        status = self._status()
        own = status["Self"]
        return Me(
            name=own["HostName"],
            dns_name=own["DNSName"].rstrip("."),
            login=status["User"][str(own["UserID"])]["LoginName"],
            user_id=own["UserID"],
        )

    def my_other_pcs(self) -> list[PeerPc]:
        status = self._status()
        return [
            PeerPc(
                name=peer["HostName"],
                dns_name=peer["DNSName"].rstrip("."),
                ip=peer["TailscaleIPs"][0],
                id=peer["ID"],  # not the key it's listed under, which a new sign-in changes
                os=peer["OS"],
                online=peer["Online"],
                last_seen=peer.get("LastSeen", ""),
            )
            for peer in _own_peers(status, status["Self"]["UserID"])
            if peer.get("OS", "").lower() not in PHONE_SYSTEMS
        ]

    def my_devices(self) -> list[Device]:
        """This PC and every untagged device of the same login, listed as far as each is known.

        Raises:
            DevicesUnavailable: Tailscale isn't installed, is signed out, didn't answer in time
                or answered something unreadable; its words and fix are fixed text.
        """
        status = _devices_status()
        own = status.get("Self")
        if not isinstance(own, dict):
            raise UNREADABLE
        user_id = own.get("UserID")
        peers = [] if user_id is None else _own_peers(status, user_id)
        devices = [_device(own, is_this_pc=True)] + [_device(peer) for peer in peers]
        return sorted(devices, key=lambda d: (not d.is_this_pc, d.is_phone, d.name.casefold()))

    def _status(self) -> dict:
        status = _json_of(["status", "--json"])
        if status.get("BackendState") != "Running":
            raise Refused("Tailscale is signed out or stopped here: sign in, then run this again")
        return status

    def connect(self, pc: PeerPc, timeout_s: float) -> http.client.HTTPSConnection:
        return _PinnedConnection(pc, timeout_s)

    @contextmanager
    def publish(self, port: int) -> Iterator[None]:
        """`tailscale serve` in the foreground, ended when this closes (or fleet dies).

        Raises:
            Refused: 8480 is taken, access is denied or HTTPS is off for the tailnet.
            FleetError: Tailscale didn't start serving.
        """
        if _is_served():
            raise Refused(f"port {SERVE_PORT} is already served: see `tailscale serve status`")
        argv = ["tailscale", "serve", f"--https={SERVE_PORT}", f"http://127.0.0.1:{port}"]
        with tempfile.TemporaryFile() as output:
            child = start_tied(argv, stdin=subprocess.DEVNULL, stdout=output, stderr=output)
            try:
                _wait_until_served(child, output)
                yield
            finally:
                child.terminate()
                child.wait()


def _own_peers(status: dict, user_id: object) -> list[dict]:
    """The peers signed in with `user_id`'s login and carrying no tag."""
    return [
        peer
        for peer in _peer_list(status)
        if peer.get("UserID") == user_id and not peer.get("Tags")
    ]


def _peer_list(status: dict) -> list[dict]:
    """The peers that are objects (a null or odd entry is skipped)."""
    peers = status.get("Peer")
    return (
        [peer for peer in peers.values() if isinstance(peer, dict)]
        if isinstance(peers, dict)
        else []
    )


def _devices_status() -> dict:
    """`tailscale status --json` for `devices`, with every failure as fixed words."""
    try:
        done = run_program(["tailscale", "status", "--json"], timeout_s=DEVICES_TIMEOUT_S)
    except FleetError as error:
        raise (NOT_INSTALLED if str(error).startswith("couldn't run") else UNREADABLE) from None
    try:
        status = json.loads(done.out or b"{}") if done.code == 0 else None
    except ValueError:
        status = None
    if not isinstance(status, dict):
        raise UNREADABLE
    if status.get("BackendState") != "Running":
        raise SIGNED_OUT
    return status


def _device(raw: dict, is_this_pc: bool = False) -> Device:
    """A Device from one status entry; a missing field reads as unknown, never a crash."""
    system = str(raw.get("OS") or "")
    seen = str(raw.get("LastSeen") or "")
    return Device(
        name=_device_name(raw),
        os=system,
        online=raw.get("Online") is True,
        last_seen=None if not seen or seen.startswith(ZERO_TIME_PREFIX) else seen,
        is_this_pc=is_this_pc,
        is_phone=system.lower() in PHONE_SYSTEMS,
    )


def _device_name(raw: dict) -> str:
    """The DNS name's first label (unique, as Tailscale shows it), else HostName, else "unnamed"."""
    label = str(raw.get("DNSName") or "").split(".")[0].strip()
    host = raw.get("HostName")
    return label or (host.strip() if isinstance(host, str) else "") or UNNAMED


def _json_of(args: list[str]) -> dict:
    try:
        done = run_program(["tailscale", *args], timeout_s=STATUS_TIMEOUT_S)
    except FleetError as error:
        raise FleetError(f"{error} (is Tailscale installed?)") from None
    if done.code != 0:
        raise Refused(f"`tailscale {args[0]}` failed: {done.err.strip()}")
    try:
        found = json.loads(done.out or b"{}")
    except ValueError:
        raise FleetError(f"`tailscale {args[0]}` answered something unreadable") from None
    if not isinstance(found, dict):
        raise FleetError(f"`tailscale {args[0]}` answered something unreadable")
    return found


def _is_served() -> bool:
    config = _json_of(["serve", "status", "--json"])
    # A foreground serve is listed under its own session.
    sections = [config, *(config.get("Foreground") or {}).values()]
    return any(str(SERVE_PORT) in (section.get("TCP") or {}) for section in sections)


def _wait_until_served(child: subprocess.Popen, output: IO[bytes]) -> None:
    deadline = time.monotonic() + PUBLISH_TIMEOUT_S
    while child.poll() is None and time.monotonic() < deadline:
        if _is_served():
            return
        time.sleep(POLL_S)
    output.seek(0)
    raise Refused(_publish_words(output.read().decode("utf-8", "replace")))


def _publish_words(said: str) -> str:
    """What to do about `tailscale serve`'s own message."""
    if "access denied" in said.lower():
        return "Tailscale refused: run `sudo tailscale set --operator=$USER`, then try again"
    link = next((word for word in said.split() if word.startswith("https://login.")), None)
    if link:
        return f"HTTPS is off for your tailnet: turn it on at {link}, then try again"
    return f"Tailscale didn't start serving port {SERVE_PORT}: {said.strip() or 'no answer'}"
