"""The `brief` command line: show the brief, away mode, and the MCP server.

    brief show [--plain]               # the brief (never acks: see below)
    brief log KIND TITLE [--detail TEXT] [--priority P] [--source NAME] [--untrusted]
              [--family KEY] [--undo JSON]   # a decision needs --undo
    brief waits [--json]               # open waits: ref, logging agent, title
    brief stale | tidy | reopen | revert | cleanup   # upkeep (brief_tool.upkeep_cli)
    brief merge REF REF [REF ...] [--title-from REF]   # fold waits into one
    brief triage run [--apply] [--rules-only]   # the daily tidy (brief_tool.triage)
    brief away on [--until SUNDAY] [--note TEXT]
    brief away off
    brief away status [--json]
    brief mcp                          # the stdio MCP server (.mcp.json runs this)

`show` prints markdown on a terminal and, when stdout isn't one (a model ran it),
one trusted line plus the framed brief. `--plain` prints the markdown even when
piped, for callers whose output goes only to the owner, never to a model (rcs's
`brief` text command). It isn't a delivery and there's no CLI ack: only a
surface that knows the owner saw the brief may ack it.

`log` appends one entry, for processes that aren't MCP clients (the sessions
daemon logs every full-auto tool call this way). `--undo` is the JSON undo
action a decision needs; signal_brief validates everything, so a decision
without one, or an untrusted entry with one, is refused.
"""

import argparse
import asyncio
import json
import logging
import os
import sys
from collections.abc import Coroutine
from typing import Any

from mcp.server.mcpserver.exceptions import ToolError
from signal_brief import (
    BRIEF_TAG,
    KINDS,
    PRIORITIES,
    BriefLogError,
    BriefPaths,
    NewEntry,
    append_entry,
    away_status,
    compose,
    local_now,
    render_model,
    render_text,
)
from signal_untrusted import framed

from brief_tool.mcp_server import AwayTools, BriefTools, build_server
from brief_tool.surface import SESSION, brief_logger, brief_surface
from brief_tool.triage import add_triage_parser
from brief_tool.upkeep_cli import EXIT_FAILED, add_upkeep_parsers
from brief_tool.waits_cli import add_waits_parser
from brief_tool.wording import CLI_BRIEF_LINE


def main(argv: list[str] | None = None) -> None:
    """Parse the arguments and run the command."""
    args = build_parser().parse_args(argv)
    # stdout is the MCP channel for `brief mcp`, so logs only ever go to stderr.
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr)
    sys.exit(args.handler(args))


def build_parser() -> argparse.ArgumentParser:
    """The argument parser for every command."""
    parser = argparse.ArgumentParser(prog="brief", description="The owner's catch-up brief.")
    commands = parser.add_subparsers(dest="command", required=True)
    show = commands.add_parser("show", help="print the brief")
    show.add_argument(
        "--plain", action="store_true", help="unframed markdown even when piped (not for models)"
    )
    show.set_defaults(handler=_run_show)
    _add_log_parser(commands)
    away = commands.add_parser("away", help="away mode").add_subparsers(dest="away", required=True)
    on = away.add_parser("on", help="turn away mode on")
    on.add_argument("--until", default="", help='e.g. "sunday", "tomorrow", 2026-10-25')
    on.add_argument("--note", default="", help="a short note")
    on.set_defaults(handler=_run_away_on)
    away.add_parser("off", help="turn away mode off").set_defaults(handler=_run_away_off)
    status = away.add_parser("status", help="away, asleep or here")
    status.add_argument("--json", action="store_true", help="print JSON instead of words")
    status.set_defaults(handler=_run_away_status)
    add_upkeep_parsers(commands)
    add_triage_parser(commands)
    add_waits_parser(commands)
    commands.add_parser("mcp", help="serve the MCP tools on stdio").set_defaults(handler=_run_mcp)
    return parser


def _add_log_parser(commands: Any) -> None:
    """The `log` command's arguments (kinds and priorities come from signal_brief)."""
    log = commands.add_parser("log", help="add one entry to the brief")
    log.add_argument("kind", choices=KINDS)
    log.add_argument("title", help="one line")
    log.add_argument("--detail", default="", help="more text")
    log.add_argument("--priority", choices=PRIORITIES, default="normal")
    log.add_argument("--source", default=SESSION, help='who logs it, e.g. "sessions"')
    log.add_argument("--untrusted", action="store_true", help="the text came from outside")
    log.add_argument("--family", default="", help="a recurring wait's family, e.g. jobhunt:digest")
    log.add_argument("--undo", default="", help='JSON {"tool": ..., "args": {...}} (decisions)')
    log.set_defaults(handler=_run_log)


def _run_log(args: argparse.Namespace) -> int:
    try:
        # Bad JSON is a ValueError, refused like any other bad entry below.
        undo = json.loads(args.undo) if args.undo else None
        new = NewEntry(
            args.kind,
            args.title,
            detail=args.detail,
            undo=undo,
            priority=args.priority,
            untrusted=args.untrusted,
            source=args.source,
            family=args.family,
        )
        entry = append_entry(BriefPaths(), new, local_now())
    except (BriefLogError, ValueError) as error:
        print(f"brief: {error}", file=sys.stderr)
        return EXIT_FAILED
    print(f"Logged as {entry.ref}.")
    return 0


def _run_show(args: argparse.Namespace) -> int:
    brief = compose(BriefPaths(), now=local_now())
    if args.plain or sys.stdout.isatty():
        print(render_text(brief).body)
    else:
        print(framed(CLI_BRIEF_LINE, render_model(brief).body, BRIEF_TAG))
    return 0


def _run_away_on(args: argparse.Namespace) -> int:
    return _print_tool_result(AwayTools(BriefPaths()).away_on(args.until, args.note))


def _run_away_off(_: argparse.Namespace) -> int:
    return _print_tool_result(AwayTools(BriefPaths()).away_off())


def _run_away_status(args: argparse.Namespace) -> int:
    if not args.json:
        return _print_tool_result(AwayTools(BriefPaths()).away_status())
    try:
        status = away_status(BriefPaths(), local_now())
    except BriefLogError as error:
        print(f"brief: {error}", file=sys.stderr)
        return EXIT_FAILED
    # The owner's note stays out: this JSON can reach a model, and the note isn't framed here.
    ends_at = status.ends_at.isoformat() if status.ends_at else None
    answer = {
        "state": status.state,
        "away_mode": ends_at is not None,  # on even while sleep mode makes state "asleep"
        "ends_at": ends_at,
        "end_given": status.end_given,
    }
    print(json.dumps(answer))
    return 0


def _print_tool_result(call: Coroutine[Any, Any, str]) -> int:
    """Run one AwayTools call and print its answer, so the CLI says what the tools say."""
    try:
        print(asyncio.run(call))
    except ToolError as error:
        print(f"brief: {error}", file=sys.stderr)
        return EXIT_FAILED
    return 0


def _run_mcp(_: argparse.Namespace) -> int:
    paths = BriefPaths()
    tools = BriefTools(paths, brief_surface(os.environ), logger=brief_logger(os.environ))
    build_server(tools, AwayTools(paths)).run("stdio")
    return 0
