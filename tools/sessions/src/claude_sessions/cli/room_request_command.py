"""`sessions room-request start|result`: how the rooms tool runs a request on another member's PC.

The arguments are one JSON object on stdin; see room_stdin.py.
"""

import argparse

from claude_sessions.cli.command import add_command
from claude_sessions.cli.room_stdin import run_stdin_op
from claude_sessions.config import Settings

# `start` is the room_request op; `result` is room_request_result.
OPS = {"start": "room_request", "result": "room_request_result"}


def run_room_request(args: argparse.Namespace, settings: Settings) -> int:
    """`sessions room-request <start|result>` with the op's arguments on stdin."""
    return run_stdin_op(f"room-request {args.sub}", OPS[args.sub], settings)


def add_room_request_command(subparsers: argparse._SubParsersAction) -> None:
    """Register `room-request` on the CLI's subparsers."""
    command = add_command(
        subparsers,
        "room-request",
        "run another member's room request (JSON arguments on stdin)",
        run_room_request,
    )
    command.add_argument("sub", choices=tuple(OPS), help="start a request or read its result")
