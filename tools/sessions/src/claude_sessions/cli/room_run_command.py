"""`sessions room-run <sub>`: how the rooms tool runs an agent on this PC.

The arguments are one JSON object on stdin ({} for tools); see room_stdin.py.
"""

import argparse

from claude_sessions.cli.command import add_command
from claude_sessions.cli.room_stdin import run_stdin_op
from claude_sessions.config import Settings

# Each is the room_run_* op of the same name.
SUBCOMMANDS = ("start", "result", "stop", "tools", "answer", "question", "cost")


def run_room_run(args: argparse.Namespace, settings: Settings) -> int:
    """`sessions room-run <sub>` with the op's arguments on stdin."""
    return run_stdin_op(f"room-run {args.sub}", f"room_run_{args.sub}", settings)


def add_room_run_command(subparsers: argparse._SubParsersAction) -> None:
    """Register `room-run` on the CLI's subparsers."""
    command = add_command(
        subparsers, "room-run", "start, read or stop a room's run (JSON on stdin)", run_room_run
    )
    command.add_argument("sub", choices=SUBCOMMANDS, help="what to do with the run")
