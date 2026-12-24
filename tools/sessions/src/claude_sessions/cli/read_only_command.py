"""`sessions read-only`: the owner's list of commands that agents run without asking.

It works on the file itself, so the daemon needn't run; the daemon reads it on every call.
"""

import argparse
import os

from claude_sessions.cli.command import add_command
from claude_sessions.config import Settings, read_only_file
from claude_sessions.read_only import ListedCommands, ReadOnlyListError
from claude_sessions.roles import AGENT_ID_ENV

EXIT_OK = 0
EMPTY_WORDS = "No commands are listed, so agents ask as usual."
OWNER_ONLY_WORDS = "Only the owner changes this list, from their own terminal."
ADDED_WORDS = (
    "Agents may now run this without asking, private jobs too unless it has a *. Signal can't "
    "check that it only reads: that is up to the program. Running agents aren't told of it "
    "until they start again."
)


def run_read_only(args: argparse.Namespace, settings: Settings) -> int:
    """`sessions read-only [add|remove COMMAND ...]`: change the list if asked, and show it.

    Raises:
        ReadOnlyListError: The command can't be listed or isn't, an agent asked, or the list
            can't be read.
    """
    listed = ListedCommands(read_only_file(settings.state_dir))
    if args.change:
        # Not a wall, only a sign: what stops an agent is that its shell asks the owner.
        if os.environ.get(AGENT_ID_ENV, "").strip():
            raise ReadOnlyListError(OWNER_ONLY_WORDS)
        if not args.listed_commands:
            raise ReadOnlyListError(f"Say which command to {args.change}, in quotes.")
        if args.change == "add":
            for command in args.listed_commands:
                listed.add(command)
            print(ADDED_WORDS)
        else:
            for command in args.listed_commands:
                listed.remove(command)
    print("\n".join(listed.commands()) or EMPTY_WORDS)
    return EXIT_OK


def add_read_only_command(subparsers: argparse._SubParsersAction) -> None:
    """Register `sessions read-only`."""
    parser = add_command(
        subparsers,
        "read-only",
        "show or change the read-only commands that agents run without asking",
        run_read_only,
    )
    parser.add_argument("change", nargs="?", choices=("add", "remove"))
    # Not "command": that is where the parser keeps the subcommand's name.
    parser.add_argument(
        "listed_commands",
        nargs="*",
        metavar="COMMAND",
        help='quoted commands, such as "/usr/bin/uptime -p"; * stands for any one word',
    )
