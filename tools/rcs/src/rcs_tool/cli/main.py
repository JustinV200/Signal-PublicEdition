"""`rcs` entry point: builds the argparse parser and runs the chosen command.

Errors the owner or an agent can act on (config, gmcli, bad input, the store ACL)
print one clean line instead of a traceback. Logging goes to stderr, because
in `rcs mcp` stdout is the protocol channel (the daemon logs to its own file).
"""

import argparse
import logging
import sys
from collections.abc import Sequence

from signal_jsonstate import StateFileError

from rcs_tool.cli import commands
from rcs_tool.config import LOG_FORMAT, ConfigError, StatePaths
from rcs_tool.engine import EngineError
from rcs_tool.notify import DEFAULT_PRIORITY, DEFAULT_SOURCE, PRIORITIES
from rcs_tool.pairing import AclError
from rcs_tool.service import DEFAULT_CONVERSATIONS, DEFAULT_MATCHES, DEFAULT_MESSAGES

EXIT_FAILED = 1
EXIT_USER_ERROR = 2
# Conventional exit code for a process ended by Ctrl+C (128 + SIGINT).
EXIT_INTERRUPTED = 130


def build_parser() -> argparse.ArgumentParser:
    """The `rcs` parser with every subcommand; parsed args carry `handler`."""
    parser = argparse.ArgumentParser(prog="rcs", description="The owner's texts and owner channel.")
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    sub.add_parser("pair", help="pair (or re-pair) with the phone; the owner runs this at the PC")
    status = sub.add_parser(
        "status", help="pairing, phone, last sync, daemon, store ACL, disk encryption"
    )
    status.add_argument(
        "--check",
        action="store_true",
        help="one JSON line for setup's check; exit 1 when not paired or the daemon is down",
    )
    conversations = sub.add_parser("conversations", help="list recent conversations")
    conversations.add_argument("--limit", type=int, default=DEFAULT_CONVERSATIONS, help="1-100")
    conversations.add_argument("--unread-only", action="store_true")
    read = sub.add_parser("read", help="read one conversation")
    read.add_argument("conversation_id")
    read.add_argument("--limit", type=int, default=DEFAULT_MESSAGES, help="1-200")
    read.add_argument("--before", default="", help="a message's time, to page back")
    search = sub.add_parser("search", help="full-text search (FTS5 syntax)")
    search.add_argument("query")
    search.add_argument("--limit", type=int, default=DEFAULT_MATCHES, help="1-50")
    owner = sub.add_parser("owner", help="the owner channel (the owner's texts to the agent)")
    owner_sub = owner.add_subparsers(dest="owner_command", required=True, metavar="COMMAND")
    set_channel = owner_sub.add_parser("set-channel", help="use a self-chat as the owner channel")
    set_channel.add_argument("conversation_id")
    set_channel.set_defaults(handler=commands.owner_set_channel_command)
    notify = sub.add_parser("notify", help="text the owner an update in the owner channel")
    notify.add_argument("text")
    notify.add_argument("--source", default=DEFAULT_SOURCE, help="who asks, e.g. job-runner")
    notify.add_argument("--priority", choices=PRIORITIES, default=DEFAULT_PRIORITY)
    sub.add_parser("daemon", help="run the sync supervisor and new-text watcher")
    sub.add_parser("mcp", help="run the stdio MCP server")

    handlers = {
        "pair": commands.pair_command,
        "status": commands.status_command,
        "conversations": commands.conversations_command,
        "read": commands.read_command,
        "search": commands.search_command,
        "notify": commands.notify_command,
        "daemon": commands.daemon_command,
        "mcp": commands.mcp_command,
    }
    for name, handler in handlers.items():
        sub.choices[name].set_defaults(handler=handler)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments and run the command.

    Args:
        argv: Arguments without the program name (default sys.argv[1:]).

    Returns:
        The process exit code.
    """
    args = build_parser().parse_args(argv)
    if args.command != "daemon":
        logging.basicConfig(level=logging.INFO, format=LOG_FORMAT, stream=sys.stderr)
    # Texts can hold characters a legacy console code page can't print (pythonw has no stdout).
    if sys.stdout is not None:
        sys.stdout.reconfigure(errors="replace")
    try:
        return args.handler(args, StatePaths())
    except (ConfigError, ValueError) as error:  # ChannelError is a ValueError
        print(f"rcs: {error}", file=sys.stderr)
        return EXIT_USER_ERROR
    except (EngineError, AclError, StateFileError) as error:
        print(f"rcs: {error}", file=sys.stderr)
        return EXIT_FAILED
    except KeyboardInterrupt:
        return EXIT_INTERRUPTED
