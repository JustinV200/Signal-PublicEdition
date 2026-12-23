"""signal_rooms.daemon: the rooms daemon, its loopback API and the client the CLI uses."""

from signal_rooms.daemon.client import DaemonClient, DaemonError, DaemonNotRunningError
from signal_rooms.daemon.main import (
    EXIT_ALREADY_RUNNING,
    EXIT_BAD_ROUTES,
    EXIT_NO_IDENTITY,
    EXIT_NO_SIDECAR,
    run_daemon,
)

__all__ = [
    "EXIT_ALREADY_RUNNING",
    "EXIT_BAD_ROUTES",
    "EXIT_NO_IDENTITY",
    "EXIT_NO_SIDECAR",
    "DaemonClient",
    "DaemonError",
    "DaemonNotRunningError",
    "run_daemon",
]
