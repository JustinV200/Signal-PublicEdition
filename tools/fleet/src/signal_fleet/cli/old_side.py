"""`fleet migrate --old`: pick the new PC, show what goes, and run the move to it."""

import http.client
import sys

from signal_fleet import payload, tools
from signal_fleet.cli import checks, screens
from signal_fleet.cli.context import FLEET, Context
from signal_fleet.cli.ops import Departing, read_record
from signal_fleet.errors import FleetError, LinkLost, PeerRefused, Refused
from signal_fleet.link import Client, Connection, PeerPc
from signal_fleet.move import Arrival, Departure, OldInfo, PeerChoice, depart
from signal_fleet.move.departure import has_let_go
from signal_fleet.paths import save_json

CODE_TRIES = 3


def migrate_old(ctx: Context) -> None:
    """Move from this PC, or go on where an earlier run stopped.

    Raises:
        FleetError: it stopped; the words say how to go on.
    """
    me = ctx.net.me()
    ops = Departing(ctx, me.name)
    ops.machine.refuse_own_terminal()
    departure = _check_role(ctx, ops)
    try:
        _move(ctx, ops, departure, me)
    except FleetError as error:
        raise type(error)(f"{error}\n\n{_how_to_go_on(ops)}") from None


def _check_role(ctx: Context, ops: Departing) -> Departure | None:
    """
    Raises:
        Refused: this PC isn't the one to send from.
    """
    arrival = read_record(ctx.paths.arrival, Arrival)
    if arrival and arrival.phase != "done":
        raise Refused(
            f"this PC is receiving a move from {arrival.peer_name} that isn't finished: run "
            f"`{FLEET} migrate --new` here, or `{FLEET} status`"
        )
    departure = ops.load()
    if departure and departure.phase == "finished":
        new = departure.peer_name
        raise Refused(
            f"this PC already handed over to {new}. If {new} didn't finish, run `{FLEET} migrate "
            f"--new` there. If {new} is gone for good, run `{FLEET} take-back` here"
        )
    return departure


def _move(ctx: Context, ops: Departing, departure: Departure | None, me) -> None:
    let_go = departure is not None and has_let_go(ops, departure)
    if not let_go:
        checks.check_branch(ctx)
        ctx.say(
            "Close every Claude Code window and any KeyForge window on this PC before going on."
        )
    pc = _pick(ctx, departure)
    ops.other = pc.name
    connection, hello = _pair(ctx, pc)
    ctx.say(f"Paired with {hello.get('name')} ({hello.get('platform')}).")
    if not let_go:
        checks.check_versions(ctx, str(hello.get("head")), me.name, pc.name)
    if departure is None:
        _tidy_identity(ctx, ops)
        _show_going(ctx, ops, pc.name)
    info = OldInfo(me.name, me.dns_name, sys.platform, checks.head_of(ctx))
    peer_id = departure.peer_id if departure else pc.id
    try:
        depart(ops, Client(connection, ops), PeerChoice(pc.name, peer_id, info))
    finally:
        connection.close()
    if ops.load().phase == "finished":
        screens.handed_over(ctx, pc.name)
    else:
        screens.nothing_handed_over(ctx, pc.name)


def _pick(ctx: Context, departure: Departure | None) -> PeerPc:
    """The new PC: the one the move under way names, else the owner's choice."""
    pcs = ctx.net.my_other_pcs()
    if departure:
        wanted = [pc for pc in pcs if pc.id == departure.peer_id]
        wanted = wanted or [pc for pc in pcs if pc.name == departure.peer_name]
        if not wanted:
            raise Refused(f"Tailscale doesn't list {departure.peer_name} any more")
        ctx.say(f"Going on with the move to {departure.peer_name}.")
        return wanted[0]
    if not pcs:
        raise Refused(
            "Tailscale shows no other PC of yours: on the new PC, install Tailscale and sign in "
            "with the same login"
        )
    ctx.say("\nWhich PC are you moving to?")
    for number, pc in enumerate(pcs, 1):
        state = "online" if pc.online else "offline"
        ctx.say(f"  {number}. {pc.name} ({pc.os}, {state})")
    while True:
        answer = ctx.ask("Its number: ").strip()
        if answer.isdecimal() and 0 < int(answer) <= len(pcs):
            return pcs[int(answer) - 1]


def _pair(ctx: Context, pc: PeerPc) -> tuple[Connection, dict]:
    """Ask for the code on the new PC's screen until it pairs.

    Raises:
        PeerRefused: three wrong codes.
        LinkLost: the new PC can't be reached.
    """
    ctx.say(f"\nOn {pc.name}, run `{FLEET} migrate --new`. It shows a code.")
    for left in reversed(range(CODE_TRIES)):
        connection = Connection(ctx.net, pc, ctx.ask(f"The code on {pc.name}: "))
        try:
            return connection, connection.open()
        except PeerRefused:
            if not left:
                raise
            ctx.say("That code didn't match. Type the newest one on its screen.")
        except (OSError, http.client.HTTPException):
            connection.close()
            raise LinkLost(
                f"can't reach {pc.name}: check that `{FLEET} migrate --new` is running there "
                "and that both PCs are on Tailscale"
            ) from None
    raise AssertionError("unreachable")


def _tidy_identity(ctx: Context, ops: Departing) -> None:
    """An identity left over from an earlier move would be taken for this one's."""
    if ops.has_identity() and (ctx.paths.rooms_state / "identity.moved.json").is_file():
        tools.activate_identity(ctx.paths.repo_root, ctx.run)


def _show_going(ctx: Context, ops: Departing, new: str) -> None:
    """Step 3: what goes and what stays, then the owner's confirmation."""
    ctx.say("\nWorking out what goes (this reads every folder, so give it a moment)...")
    sources, keyforge = ops.sources()
    rows = payload.going(ctx.paths, sources, keyforge)
    save_json(ctx.paths.going, [[row.name, row.status, row.bytes, row.words] for row in rows])
    print_going(ctx, rows)
    ctx.say("\nSignal will be turned off on BOTH PCs until the move ends or you cancel it.")
    while ctx.ask(f"Type the new PC's name ({new}) to start, or Ctrl+C to stop: ").strip() != new:
        pass


def print_going(ctx: Context, rows) -> None:
    """The going / not going list, with sizes."""
    headings = (
        ("whole", "GOING, everything in it"),
        ("git", "GOING, git work only (the size is what stays behind)"),
        ("no", "NOT GOING (stays on this PC)"),
    )
    for status, heading in headings:
        ctx.say(f"\n{heading}:")
        for row in rows:
            if row.status == status:
                ctx.say(f"  {row.name}  {payload.size_words(row.bytes)}  {row.words}")
    ctx.say(
        "\nTo take a folder along, add it to `extra_paths` in tools/backup/backup.toml and start "
        "again."
    )


def _how_to_go_on(ops: Departing) -> str:
    departure = ops.load()
    if departure is None:
        return f"Nothing was changed. Fix that, then run `{FLEET} migrate --old` again."
    new = departure.peer_name
    if has_let_go(ops, departure):
        return (
            f"This PC has handed over. Run `{FLEET} migrate` on both PCs to finish. If {new} was "
            f"reinstalled or wiped and can't finish, run `{FLEET} take-back` here."
        )
    return (
        "Nothing was handed over. To go on, fix that and run "
        f"`{FLEET} migrate --old` here again, with `migrate --new` running on {new}. "
        f"To undo the move, run `{FLEET} cancel` here."
    )
