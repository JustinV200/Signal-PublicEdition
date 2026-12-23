"""Proof that Signal is off here, and the daemon locks held while it is.

Nothing on or running among the switches, nothing on the sessions or console port, none of the
daemons a client starts (on_demand.py), and each daemon's lock taken. The locks stay held until
close(), so none of those with a lock can be started by hand meanwhile.
"""

import json
import os
import platform
import socket
import sys
import time
from collections.abc import Callable
from pathlib import Path

from signal_jsonstate import StateFileError, state_lock

from signal_fleet.errors import StillRunning
from signal_fleet.machine import on_demand
from signal_fleet.machine.switches import Switches
from signal_fleet.paths import FleetPaths

LIMIT_S = 60
POLL_S = 2.0
CONNECT_TIMEOUT_S = 5
LOCK_NAME = "daemon.lock"
LOCKED_TOOLS = ("rooms", "trading-desk", "scheduler", "rcs", "analysis-chamber")
SESSIONS_PORT, CONSOLE_PORT = 8766, 8790
SESSIONS_PORT_KEY = "SESSIONS_DAEMON_PORT"

# The locks this process holds: a second lock on the same file fails even for its owner.
_held: dict[Path, object] = {}


def lock_path(paths: FleetPaths, tool: str) -> Path:
    """The tool's daemon lock."""
    if tool == "rooms":
        return paths.rooms_state / LOCK_NAME
    return paths.repo_root / "tools" / tool / ".state" / LOCK_NAME


def hold(path: Path) -> bool:
    """Take the lock and keep it; False when another process has it."""
    if path in _held:
        return True
    lock = state_lock(path)
    try:
        lock.__enter__()
    except StateFileError:
        return False
    _held[path] = lock
    return True


def is_held(path: Path) -> bool:
    """Whether this process holds the lock."""
    return path in _held


def release(path: Path) -> None:
    """Let the lock go, if this process holds it."""
    lock = _held.pop(path, None)
    if lock is not None:
        lock.__exit__(None, None, None)


def sessions_ports(paths: FleetPaths) -> set[int]:
    """Where a sessions daemon could be: the default, or what the environment or .env sets."""
    found = [os.environ.get(SESSIONS_PORT_KEY, "")]
    try:
        for line in (paths.repo_root / ".env").read_text("utf-8-sig", "replace").splitlines():
            key, _, value = line.partition("=")
            if key.strip() == SESSIONS_PORT_KEY:
                found.append(value.strip().strip("\"'"))
    except FileNotFoundError:
        pass
    ports = {int(value) for value in found if value.isdigit()}
    # Linux's sessions unit reads no .env, so its daemon can be on the default whatever .env says.
    if sys.platform != "win32":
        ports.add(SESSIONS_PORT)
    return ports or {SESSIONS_PORT}


def console_port(paths: FleetPaths) -> int:
    """The console's port, as setup stored it."""
    try:
        data = json.loads((paths.repo_root / ".setup" / "progress.json").read_text("utf-8"))
        return int(data["answers"]["port"])
    except (OSError, ValueError, KeyError, TypeError):
        return CONSOLE_PORT


def is_listening(port: int) -> bool:
    """Whether something accepts connections on this PC's `port`."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=CONNECT_TIMEOUT_S):
            return True
    except ConnectionRefusedError:
        return False
    except OSError:  # no answer at all isn't proof that nothing is there
        return True


class Proof:
    """`with Proof(...)`, or enter it and close() at the handover, the cancel or the end."""

    def __init__(
        self,
        paths: FleetPaths,
        switches: Switches,
        ports: tuple[int, ...] | None = None,  # None: this install's own two
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._paths = paths
        self._switches = switches
        self._ports = ports
        self._sleep = sleep
        self._clock = clock

    def __enter__(self) -> "Proof":
        """Wait until all of it is off, and take the locks.

        Raises:
            StillRunning: names each thing left after LIMIT_S.
        """
        deadline = self._clock() + LIMIT_S
        while left := self._left():
            if self._clock() >= deadline:
                self.close()
                words = f"on {platform.node()}, close {', '.join(left)}"
                raise StillRunning(f"{words}, then run this again")
            self._sleep(POLL_S)
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        """Release the locks."""
        for tool in LOCKED_TOOLS:
            release(lock_path(self._paths, tool))

    def _left(self) -> list[str]:
        ports = self._ports
        if ports is None:
            ports = (*sorted(sessions_ports(self._paths)), console_port(self._paths))
        left = self._switches.still_on()
        left += [f"what listens on port {port}" for port in ports if is_listening(port)]
        left += on_demand.running(self._paths)
        for tool in LOCKED_TOOLS:
            path = lock_path(self._paths, tool)
            # A tool without a .state never ran here.
            if path.parent.is_dir() and not hold(path):
                left.append(f"the {tool} daemon")
        return left
