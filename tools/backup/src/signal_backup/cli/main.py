"""The `backup` command. Each package registers its own subcommands; a command is a function
`run(paths, args)` returning the exit code.
"""

import argparse
import sys

from signal_backup import engine, key, parts, restore, run
from signal_backup.errors import BackupError
from signal_backup.paths import default_paths, is_unasked_worktree

_REGISTER = (parts.register, engine.register, key.register, run.register, restore.register)


def build_parser() -> argparse.ArgumentParser:
    """The parser with every package's commands."""
    parser = argparse.ArgumentParser(prog="backup", description="Back up this PC's Signal state.")
    commands = parser.add_subparsers(dest="command", required=True)
    for register in _REGISTER:
        register(commands)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run one command.

    Returns:
        Its exit code; 1 for a backup error, 2 for a wrong command line or a worktree.
    """
    for stream in (sys.stdout, sys.stderr):
        if stream is not None:  # pythonw has none
            stream.reconfigure(errors="replace")
    args = build_parser().parse_args(argv)
    paths = default_paths()
    if is_unasked_worktree(paths):
        print("run this from the main checkout", file=sys.stderr)
        return 2
    try:
        return args.run(paths, args)
    except BackupError as error:
        print(error, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
