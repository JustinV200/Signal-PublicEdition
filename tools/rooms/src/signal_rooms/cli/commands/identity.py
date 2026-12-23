"""`rooms identity init` and `rooms profile show|set`.

`identity init` makes the keys, once. `profile show` reads the public halves from identity.json,
and `profile set` saves the profile then asks a running daemon to reload, so peers see the change
after its sidecar restarts with a freshly signed hello. The `identity` commands that move the
keys to another PC are in _identity_move.py.
"""

import argparse
import socket
from dataclasses import replace
from pathlib import Path

from signal_rooms.cli.commands import _identity_move
from signal_rooms.cli.common import print_json, reload_if_running
from signal_rooms.identity import (
    IdentityError,
    Profile,
    ProfileError,
    create_identity,
    fingerprint,
    has_identity,
    load_profile,
    moving_words,
    public_keys,
    save_profile,
    validate_name,
)
from signal_rooms.paths import state_dir
from signal_rooms.relays import RelayConfig, save_relays


def register(commands: argparse._SubParsersAction) -> None:
    """Add the identity and profile commands to the CLI."""
    identity = commands.add_parser("identity", help="this install's keys").add_subparsers(
        dest="identity_command", required=True
    )
    init = identity.add_parser("init", help="make this install's identity (once)")
    init.add_argument("--name", help="display name (asked if missing)")
    init.add_argument("--machine", help="machine name (default: this computer's name)")
    init.set_defaults(handler=_init)
    _identity_move.add_commands(identity)

    profile = commands.add_parser("profile", help="the name others see").add_subparsers(
        dest="profile_command", required=True
    )
    profile.add_parser("show", help="profile, fingerprint and node id").set_defaults(handler=_show)
    change = profile.add_parser("set", help="change the profile")
    change.add_argument("--name")
    change.add_argument("--machine")
    avatar = change.add_mutually_exclusive_group()
    avatar.add_argument("--avatar", metavar="PATH", help="an image file (kept local for now)")
    avatar.add_argument("--no-avatar", action="store_true")
    change.set_defaults(handler=_set)


def _init(args: argparse.Namespace) -> int:
    directory = state_dir()
    if has_identity(directory):
        raise IdentityError("This install already has an identity; keys are never replaced.")
    if words := moving_words(directory):
        raise IdentityError(f"No identity is made: {words}")
    name = args.name if args.name is not None else _ask_name()
    profile = Profile(
        validate_name(name, "display name"),
        validate_name(args.machine or socket.gethostname(), "machine name"),
    )
    identity = create_identity(directory)
    save_profile(directory, profile)
    save_relays(directory, RelayConfig())
    print_json(_summary(profile, identity.identity_public_key, identity.endpoint_id))
    return 0


def _ask_name() -> str:
    try:
        return input("Display name: ")
    except EOFError:
        raise ProfileError("No display name given (no terminal to ask on); use --name.") from None


def _show(_args: argparse.Namespace) -> int:
    directory = state_dir()
    identity_key, endpoint_id = public_keys(directory)
    print_json(_summary(load_profile(directory), identity_key, endpoint_id))
    return 0


def _set(args: argparse.Namespace) -> int:
    directory = state_dir()
    current = load_profile(directory)
    changes: dict = {}
    if args.name is not None:
        changes["display_name"] = args.name
    if args.machine is not None:
        changes["machine_name"] = args.machine
    if args.no_avatar:
        changes["avatar_path"] = None
    if args.avatar is not None:
        changes["avatar_path"] = str(Path(args.avatar).expanduser().resolve())
    updated = replace(current, **changes)
    save_profile(directory, updated)  # validates every field
    identity_key, endpoint_id = public_keys(directory)
    print_json(
        {**_summary(load_profile(directory), identity_key, endpoint_id), **reload_if_running()}
    )
    return 0


def _summary(profile: Profile, identity_key: str, endpoint_id: str) -> dict:
    return {
        "fingerprint": fingerprint(bytes.fromhex(identity_key)),
        "node_id": endpoint_id,
        "display_name": profile.display_name,
        "machine_name": profile.machine_name,
        "avatar_path": profile.avatar_path,
    }
