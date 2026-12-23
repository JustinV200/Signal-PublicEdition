"""The CLI command lines an install runs, and a free port for its sessions daemon.

Shared by sessions_env.py and the remote helpers (scripts/remote/), which need them without
importing the cluster.
"""

import socket
import sys

from signal_rooms.paths import REPO_ROOT


def sessions_command(*words: str) -> list[str]:
    """The `sessions` CLI from this checkout; run it with an isolated install's `env()`."""
    project = str(REPO_ROOT / "tools" / "sessions")
    return ["uv", "run", "--project", project, "--frozen", "--no-sync", "sessions", *words]


def cli_command(program: str, *words: str) -> list[str]:
    """The `rooms` or `sessions` CLI from this checkout."""
    if program == "sessions":
        return sessions_command(*words)
    if program == "rooms":
        return [sys.executable, "-m", "signal_rooms", *words]
    raise ValueError(f"no CLI called {program}")


def free_port() -> str:
    """A loopback port nothing is bound to right now."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return str(probe.getsockname()[1])
