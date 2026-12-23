"""The `rooms` command line. Every command prints JSON, or one plain error line and exits 1.

Commands live in `cli/commands/`, one module per feature, and are found by `build_parser`.
"""

import argparse
import importlib
import os
import pkgutil
import sys
from types import ModuleType

from signal_rooms.cli import commands as commands_package
from signal_rooms.cli.common import USER_ERRORS

# Runs that other members steer (spec 7.8). Not a boundary (their tool limits are): a second
# refusal for a run whose owner gave it a shell.
_ROOM_ROLES = ("room_agent", "room_request")


def _command_modules() -> list[ModuleType]:
    """Import every public module of `cli/commands/`, sorted by name."""
    names = sorted(
        info.name
        for info in pkgutil.iter_modules(commands_package.__path__)
        if not info.name.startswith("_")
    )
    return [importlib.import_module(f"{commands_package.__name__}.{name}") for name in names]


def build_parser() -> argparse.ArgumentParser:
    """The argparse tree for every command.

    Raises:
        RuntimeError: A command module has no `register`.
    """
    parser = argparse.ArgumentParser(prog="rooms", description="Signal rooms: identity and links.")
    subcommands = parser.add_subparsers(dest="command", required=True)
    for module in _command_modules():
        if not callable(getattr(module, "register", None)):
            raise RuntimeError(f"{module.__name__} has no register(commands)")
        module.register(subcommands)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run one command; returns the process exit code (0 ok, 1 a refused or failed command)."""
    if os.environ.get("SIGNAL_AGENT_ROLE") in _ROOM_ROLES:
        print("Room agents can't use the rooms command.", file=sys.stderr)
        return 1
    args = build_parser().parse_args(argv)
    errors = USER_ERRORS + tuple(
        error for module in _command_modules() for error in getattr(module, "ERRORS", ())
    )
    try:
        return args.handler(args)
    except errors as error:
        print(error, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 1


__all__ = ["build_parser", "main"]
