"""`trading-desk` entry point: the argument parser and dispatch (handlers: commands.py,
control.py, schedules.py, stats.py).

Commands: run, check, books, stats, backfill-reasoning, golive, pause and resume (a book's
new trades), and schedules [pause|resume|run|remove|set <id> [--when HH:MM]] (the timers,
spec 7.18)."""

import argparse
from collections.abc import Sequence

from trading_desk.cli import backfill, commands, control, schedules, stats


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
    books = sub.add_parser(
        "books", help="list the books (live numbers from the daemon; never keys)"
    )
    books.set_defaults(handler=control.books)
    table = sub.add_parser(
        "stats", help="per book and source: open, closed, win rate, realized P&L"
    )
    table.set_defaults(handler=stats.stats)
    for command in (books, table):
        command.add_argument(
            "--json", action="store_true", help="one JSON object instead of the table"
        )
    timers = sub.add_parser("schedules", help="the daemon's timers as the tool schedules contract")
    timers.add_argument("action", nargs="?", choices=["pause", "resume", "run", "remove", "set"])
    timers.add_argument("schedule_id", nargs="?")
    timers.add_argument("--when", metavar="HH:MM", help="with set: the new time (New York)")
    timers.add_argument("--json", action="store_true", help="accepted; the output is always JSON")
    timers.set_defaults(handler=schedules.schedules)
    fill = sub.add_parser(
        "backfill-reasoning",
        help="one-time: summarise older theses into the readable fields "
        "(dry run unless --apply; backs up desk.db first)",
    )
    fill.add_argument("--apply", action="store_true", help="call Haiku and write the summaries")
    fill.set_defaults(handler=backfill.backfill_reasoning_command)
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
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "schedules":
        _check_schedules_args(parser, args)
    return args.handler(args)


def _check_schedules_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Exit 2 (usage error) unless an action has an id, and --when goes with `set` only."""
    if args.action and not args.schedule_id:
        parser.error(f"schedules {args.action} needs a schedule id")
    if args.schedule_id and not args.action:
        parser.error("a schedule id needs an action: pause, resume, run, remove or set")
    if (args.action == "set") != (args.when is not None):
        parser.error("--when goes with `set`, and `set` needs --when")
