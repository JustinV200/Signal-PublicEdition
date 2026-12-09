"""`trading-desk` entry point: the argument parser and dispatch (handlers: commands.py,
control.py, stats.py)."""

import argparse
from collections.abc import Sequence

from trading_desk.cli import commands, control, stats


def build_parser() -> argparse.ArgumentParser:
    """Build the parser with every subcommand; each sets `handler` to its function."""
    parser = argparse.ArgumentParser(
        prog="trading-desk", description="Autonomous Alpaca trading inside a fixed pot."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("run", help="run the daemon in the foreground").set_defaults(
        handler=commands.run
    )
    sub.add_parser(
        "check", help="health check: config loads, migrations apply, daemon (JSON line)"
    ).set_defaults(handler=commands.check)
    sub.add_parser(
        "books", help="list the books (live numbers from the daemon; never keys)"
    ).set_defaults(handler=control.books)
    sub.add_parser(
        "stats", help="per book and source: open, closed, win rate, realized P&L"
    ).set_defaults(handler=stats.stats)
    golive = sub.add_parser("golive", help="print the manual steps to take a book live")
    golive.add_argument("book", help="the book's name")
    golive.set_defaults(handler=commands.golive)
    for name, is_paused, words in (("pause", True, "stop"), ("resume", False, "restart")):
        _add_pause(sub, name, is_paused, f"{words} new trades (exits keep running)")
    return parser


def _add_pause(sub: argparse._SubParsersAction, name: str, is_paused: bool, help_text: str) -> None:
    """Add `pause` or `resume`: one book by name, or --all."""
    command = sub.add_parser(name, help=help_text)
    target = command.add_mutually_exclusive_group(required=True)
    target.add_argument("book", nargs="?", help="the book's name")
    target.add_argument("--all", action="store_true", help="every book")
    command.set_defaults(handler=control.set_paused, is_paused=is_paused)


def main(argv: Sequence[str] | None = None) -> int:
    """Parse the command line and run the subcommand.

    Args:
        argv: Arguments without the program name; None means sys.argv.

    Returns:
        The process exit code.
    """
    args = build_parser().parse_args(argv)
    return args.handler(args)
