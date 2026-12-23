"""`rooms check`: setup's verify step. Identity present, sidecar binary found, daemon running.

Prints one line per check, then a last line of JSON {words, fix, command} (the contract in
tools/setup/README.md, "Verify checks"). Exit 0 only when all three pass. Needs no key access.
"""

import argparse
import json
import os

from signal_rooms.daemon import DaemonClient, DaemonError
from signal_rooms.identity import has_identity
from signal_rooms.paths import find_sidecar, state_dir

SETUP_COMMAND = "setup rooms"


def register(commands: argparse._SubParsersAction) -> None:
    """Add `rooms check` to the CLI."""
    commands.add_parser("check", help="is rooms set up and running?").set_defaults(handler=_check)


def _daemon_running() -> bool:
    try:
        DaemonClient(state_dir()).status()
    except DaemonError:
        return False
    return True


def _sidecar_check() -> tuple[bool, str]:
    """Whether the sidecar is there and can run, and what to do when not.

    A download keeps no execute bit on Linux; `os.X_OK` is always true for a file on Windows.
    """
    path = find_sidecar()
    if path is None:
        return False, "Put the sidecar binary in tools/rooms/bin."
    return os.access(path, os.X_OK), f"Make the sidecar runnable: chmod +x {path}"


def _check(_args: argparse.Namespace) -> int:
    # (what is checked, whether it passes, what to do when it doesn't)
    checks = [
        ("identity", has_identity(state_dir()), "Make the identity with setup rooms."),
        ("sidecar binary", *_sidecar_check()),
        ("daemon", _daemon_running(), "Start the rooms daemon with setup rooms."),
    ]
    for name, passed, _ in checks:
        print(f"{'ok' if passed else 'MISSING'}: {name}")
    failed = [(name, fix) for name, passed, fix in checks if not passed]
    if not failed:
        print(json.dumps({"words": "identity set, sidecar found, daemon running"}))
        return 0
    words = "not ready: " + ", ".join(name for name, _ in failed)
    print(json.dumps({"words": words, "fix": failed[0][1], "command": SETUP_COMMAND}))
    return 1
