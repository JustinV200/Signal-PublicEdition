"""`rooms identity send|receive|activate|drop`: the steps `fleet migrate` runs to move an identity.

Fleet pipes `send` on the old PC into `receive` on the new one, holding the daemon's lock. `send`
prints private keys, so it only writes to a pipe, only after being asked in words on stdin, and
only while fleet's away.json says this PC is moving. `activate` of an arriving identity waits for
fleet's arrival.json to say the old PC has let go, so two PCs never hold a live identity.
identity.py adds the commands (the loader skips this file's `_` name).
"""

import argparse
import json
import sys
from pathlib import Path

from signal_rooms.cli.common import CommandError, print_json
from signal_rooms.identity import (
    ARRIVING_FILE,
    activate_identity,
    drop_arriving,
    receive_identity,
    send_identity,
)
from signal_rooms.paths import REPO_ROOT, state_dir

SEND_REQUEST = {"v": 1, "for": "fleet"}
# Where `fleet migrate` keeps what it's doing.
FLEET_STATE = Path("tools", "fleet", ".state")


def add_commands(identity: argparse._SubParsersAction) -> None:
    """Add the four commands to `rooms identity`'s subcommands."""
    for name, handler, text in (
        ("send", _send, "print the keys for `receive` on another PC (pipes only)"),
        ("receive", _receive, "take what `send` printed, on stdin, without using it yet"),
        ("activate", _activate, "start using the received identity"),
        ("drop", _drop, "throw the received identity away"),
    ):
        identity.add_parser(name, help=text).set_defaults(handler=handler)


def _send(_args: argparse.Namespace) -> int:
    if sys.stdout.isatty():
        raise CommandError("This prints private keys, so it only writes to a pipe (fleet migrate).")
    if _read_json(sys.stdin.readline()) != SEND_REQUEST:
        raise CommandError("`identity send` is run by `fleet migrate`.")
    if _fleet_value("away.json", "state") != "moving":
        raise CommandError("No move from this PC is going on; see `fleet status`.")
    print_json(send_identity(state_dir()))
    return 0


def _receive(_args: argparse.Namespace) -> int:
    receive_identity(state_dir(), _read_json(sys.stdin.read()))
    print_json({"received": True})
    return 0


def _activate(_args: argparse.Namespace) -> int:
    # With nothing arriving it only tidies an identity that's already active.
    arriving = (state_dir() / ARRIVING_FILE).is_file()
    if arriving and _fleet_value("arrival.json", "phase") not in ("released", "placed"):
        raise CommandError("The old PC hasn't let go of this identity; see `fleet status`.")
    activate_identity(state_dir())
    print_json({"activated": True})
    return 0


def _drop(_args: argparse.Namespace) -> int:
    drop_arriving(state_dir())
    print_json({"dropped": True})
    return 0


def _fleet_value(name: str, field: str) -> object:
    """`field` of one of fleet's state files, or None when it's missing or unreadable."""
    try:
        return json.loads((REPO_ROOT / FLEET_STATE / name).read_text(encoding="utf-8"))[field]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _read_json(text: str) -> object:
    try:
        return json.loads(text)
    except ValueError:
        # `from None`: the error could quote the input, which holds keys.
        raise CommandError("What arrived on stdin isn't JSON.") from None
