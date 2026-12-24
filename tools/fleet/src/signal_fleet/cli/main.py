"""The `fleet` command: read the arguments, check who is asking, run one command."""

import argparse
import logging
import sys

from signal_fleet import checklist
from signal_fleet.cli import check, devices, new_side, old_side, status, undo
from signal_fleet.cli.context import FLEET, Context, one_at_a_time, real_context, require_owner
from signal_fleet.cli.ops import Receiving
from signal_fleet.errors import FleetError, Refused
from signal_fleet.link import TailscaleNet
from signal_fleet.move import WasOn

_QUESTION = "Is this the old PC (sending) or the new PC (receiving)? Type `old` or `new`: "


def build_parser() -> argparse.ArgumentParser:
    """Every command and its options."""
    parser = argparse.ArgumentParser(prog="fleet", description="Move Signal to another PC.")
    commands = parser.add_subparsers(dest="command", required=True)
    migrate = commands.add_parser("migrate", help="move to another PC (run on both)")
    side = migrate.add_mutually_exclusive_group()
    side.add_argument("--old", action="store_true", help="this PC is the one being left")
    side.add_argument("--new", action="store_true", help="this PC is the one moved to")
    side.add_argument("--check", action="store_true", help="only look: what a move would do")
    migrate.add_argument("--as-if", help="for --check: linux:/home/<name>/Signal")
    for name, text in (
        ("cancel", "undo a move that hasn't handed over"),
        ("take-back", "old PC: be Signal again when the new PC is gone for good"),
        ("finish-alone", "new PC: take over when the old PC is gone for good"),
        ("status", "where the move stands and what to run next"),
        ("checklist", "what is left to do by hand"),
        ("check", "one line for setup: whether Tailscale is ready"),
    ):
        commands.add_parser(name, help=text)
    listing = commands.add_parser("devices", help="your devices on Tailscale, and which are online")
    listing.add_argument("--json", action="store_true", help="one JSON object, for the console")
    return parser


def _migrate(ctx: Context, args: argparse.Namespace) -> None:
    ctx.say(f"(Each `fleet ...` command means `{FLEET} ...`, typed in the Signal folder.)")
    side = "old" if args.old else "new" if args.new else ""
    while side not in ("old", "new"):
        side = ctx.ask(_QUESTION).strip().lower()
    (old_side.migrate_old if side == "old" else new_side.migrate_new)(ctx)


def _turn_on_tool(ctx: Context, tool: str) -> list[str]:
    """A ticked line lets `tool` on again: turn on what the finish would have for it."""
    if ctx.paths.away.exists():
        raise Refused("Signal is off here because of a move; see `fleet status`")
    ops = Receiving(ctx)
    arrival = ops.load()
    if arrival is None:
        raise Refused("there is no finished move to this PC")
    was_on = arrival.was_on
    own = WasOn(
        enabled=tuple(name for name in was_on.enabled if was_on.tools.get(name) == tool),
        running=tuple(name for name in was_on.running if was_on.tools.get(name) == tool),
        sessions=was_on.sessions and tool == "sessions",
        tools=was_on.tools,
    )
    also = (tool,) if tool in arrival.sender_on else ()
    ops.turn_on(own, (), also)
    return ops.stayed_off


def _checklist(ctx: Context, args: argparse.Namespace) -> None:
    ops = Receiving(ctx)
    arrival = ops.load()
    if arrival and arrival.phase == "done":
        ops.clear_staging()  # left by a run that died right after finishing
    checklist.walk(ctx.paths, ctx.ask, ctx.say, lambda tool: _turn_on_tool(ctx, tool))


_OWNER_ONLY = {
    "migrate": _migrate,
    "cancel": lambda ctx, args: undo.cancel(ctx),
    "take-back": lambda ctx, args: undo.take_back_here(ctx),
    "finish-alone": lambda ctx, args: undo.finish_alone_here(ctx),
    "checklist": _checklist,
}


def run_command(ctx: Context, args: argparse.Namespace) -> int:
    """Run the parsed command against `ctx`; returns the exit code."""
    if args.command == "check":
        return status.check(ctx)
    if args.command == "status":
        ctx.say("\n".join(status.status_lines(ctx)))
        return 0
    if args.command == "migrate" and args.check:
        check.check_move(ctx, args.as_if)
        return 0
    require_owner(ctx)
    with one_at_a_time(ctx):
        _log_to(ctx)
        _OWNER_ONLY[args.command](ctx, args)
    return 0


def _log_to(ctx: Context) -> None:
    """fleet.log: the door's requests (method, route, status) and nothing they carry."""
    handler = logging.FileHandler(ctx.paths.log, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(name)s %(message)s"))
    log = logging.getLogger("fleet")
    for old in list(log.handlers):
        log.removeHandler(old)
        old.close()
    log.addHandler(handler)
    log.setLevel(logging.INFO)


def run(argv: list[str], make_context, make_net=TailscaleNet) -> int:
    """Parse `argv`, run it and put any failure in words.

    `devices` only reads the network, so it runs without a context: it works from any checkout
    and whatever state a move is in.

    Returns:
        0 done, 1 it stopped, 130 the owner stopped it.
    """
    args = build_parser().parse_args(argv)
    if args.command == "devices":
        return devices.devices(make_net, args.json, print)
    ctx = None
    try:
        ctx = make_context()
        return run_command(ctx, args)
    except FleetError as error:
        print(f"\nStopped: {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(
            f"\nStopped: {error}\nFix that and run the same command again; `{FLEET} status` says "
            "where the move stands.",
            file=sys.stderr,
        )
        return 1
    except (KeyboardInterrupt, EOFError):
        print(
            f"\nStopped by you. `{FLEET} status` says where the move stands and what to run next.",
            file=sys.stderr,
        )
        return 130


def main(argv: list[str] | None = None) -> int:
    """The `fleet` script."""
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")
    return run(sys.argv[1:] if argv is None else argv, real_context)
