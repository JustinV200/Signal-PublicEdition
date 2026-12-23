"""The `fleet` command as a rehearsal runs it: the same code, over SSH tunnels for Tailscale.

It refuses unless the home folder holds a `fleet-rehearsal` marker, so that it can never run on
a PC with a live Signal. The marker is JSON: {"role", "name", "peer", "port", "sessions"}.
"""

import contextlib
import http.client
import json
import os
import socket
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from signal_fleet.cli.context import Context
from signal_fleet.cli.main import run
from signal_fleet.link import Me, PeerPc
from signal_fleet.machine.proof import console_port
from signal_fleet.paths import real_paths

LOGIN = "rehearsal@example.com"
MARKER = Path.home() / "fleet-rehearsal"


def _dns(name: str) -> str:
    return f"{name}.rehearsal.test"


class RehearsalNet:
    """`Net` over the tunnel: 127.0.0.1:<port> on either VM leads to the new one's door."""

    def __init__(self, marker: dict) -> None:
        self.marker = marker

    def me(self) -> Me:
        name = self.marker["name"]
        return Me(name, _dns(name), LOGIN, 1)

    def my_other_pcs(self) -> list[PeerPc]:
        name = self.marker["peer"]
        return [PeerPc(name, _dns(name), "127.0.0.1", f"{name}-id", "linux", True, "")]

    @contextmanager
    def publish(self, port: int) -> Iterator[None]:
        """What `tailscale serve` does: a fixed port that leads to the door's."""
        front = socket.create_server(("127.0.0.1", self.marker["port"]))
        threading.Thread(target=_accept, args=(front, port), daemon=True).start()
        try:
            yield
        finally:
            front.close()

    def connect(self, pc: PeerPc, timeout_s: float) -> http.client.HTTPConnection:
        return _Connection("127.0.0.1", self.marker["port"], timeout=timeout_s)


class _Connection(http.client.HTTPConnection):
    """Adds the login header that Serve would add."""

    def request(self, method, url, body=None, headers=None, **kwargs) -> None:
        headers = {**(headers or {}), "Tailscale-User-Login": LOGIN}
        super().request(method, url, body=body, headers=headers, **kwargs)


def _accept(front: socket.socket, door_port: int) -> None:
    while True:
        try:
            outer, _ = front.accept()
        except OSError:
            return  # closed: the command ended
        inner = socket.create_connection(("127.0.0.1", door_port))
        for source, target in ((outer, inner), (inner, outer)):
            threading.Thread(target=_pump, args=(source, target), daemon=True).start()


def _pump(source: socket.socket, target: socket.socket) -> None:
    try:
        while data := source.recv(1 << 16):
            target.sendall(data)
    except OSError:
        pass
    for end in (source, target):
        with contextlib.suppress(OSError):
            end.shutdown(socket.SHUT_RDWR)


def main(role: str) -> int:
    """Run a fleet command of `sys.argv` as the rehearsal's `role` ("old" or "new")."""
    try:
        marker = json.loads(MARKER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        print(f"refused: {MARKER} isn't there; this is only for a rehearsal", file=sys.stderr)
        return 1
    if marker.get("role") != role:
        print(f"refused: this home is the {marker.get('role')} side", file=sys.stderr)
        return 1
    # For every program fleet starts: this VM's own sessions daemon has the default port.
    os.environ["SESSIONS_DAEMON_PORT"] = str(marker["sessions"])
    # Only this user's ports: the default one is the VM's own daemon, which the proof would see.
    ports = (marker["sessions"], console_port(real_paths()))
    return run(
        sys.argv[1:],
        lambda: Context(paths=real_paths(), net=RehearsalNet(marker), ports=ports),
    )
