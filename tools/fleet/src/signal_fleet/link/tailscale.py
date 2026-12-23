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
        user_id = status["Self"]["UserID"]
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
            for peer in (status.get("Peer") or {}).values()
            if peer.get("UserID") == user_id
            and not peer.get("Tags")
            and peer.get("OS", "").lower() not in PHONE_SYSTEMS
        ]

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


def _json_of(args: list[str]) -> dict:
    try:
        done = run_program(["tailscale", *args], timeout_s=STATUS_TIMEOUT_S)
    except FleetError as error:
        raise FleetError(f"{error} (is Tailscale installed?)") from None
    if done.code != 0:
        raise Refused(f"`tailscale {args[0]}` failed: {done.err.strip()}")
    try:
        return json.loads(done.out or b"{}")
    except ValueError:
        raise FleetError(f"`tailscale {args[0]}` answered something unreadable") from None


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
