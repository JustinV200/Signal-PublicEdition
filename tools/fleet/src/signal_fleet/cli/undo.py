"""`fleet cancel`, `fleet take-back` and `fleet finish-alone`."""

import http.client

from signal_fleet.cli import screens
from signal_fleet.cli.context import FLEET, Context
from signal_fleet.cli.ops import Departing, Receiving, read_record, tidy_refs
from signal_fleet.errors import FleetError, Refused
from signal_fleet.link import Client, Connection
from signal_fleet.move import (
    OATH,
    Arrival,
    Arriving,
    Departure,
    Oath,
    cancel_departure,
    finish_alone,
    take_back,
)
from signal_fleet.move.departure import has_let_go

NO_MOVE = "no move is under way on this PC"


def cancel(ctx: Context) -> None:
    """Undo a move that hasn't handed over, from whichever side this PC is on.

    Raises:
        Refused: it can't be undone from here; the words say what can.
    """
    arrival = read_record(ctx.paths.arrival, Arrival)
    if arrival and arrival.phase != "done":
        _cancel_new(ctx, arrival)
    elif read_record(ctx.paths.departure, Departure):
        _cancel_old(ctx)
    else:
        ctx.say("The move to this PC is finished; there is nothing to cancel."
                if arrival else NO_MOVE)  # fmt: skip


def _cancel_new(ctx: Context, arrival: Arrival) -> None:
    ops = Receiving(ctx)
    Arriving(ops).cancel_here()
    ctx.say(f"The move from {arrival.peer_name} is dropped on this PC, and Signal here is as it "
            "was before.")  # fmt: skip
    for line in ops.stayed_off:
        ctx.say(f"  {line}")
    ctx.say(f"On {arrival.peer_name}, run `{FLEET} cancel` to turn its Signal back on.")


def _cancel_old(ctx: Context) -> None:
    ops = Departing(ctx, ctx.env.get("COMPUTERNAME", "this PC"))
    departure = ops.load()
    ops.other = new = departure.peer_name
    peer = None if has_let_go(ops, departure) else _reach(ctx, ops, departure)
    words = cancel_departure(ops, peer)
    tidy_refs(ctx.paths, ctx.say)
    ctx.say(f"\nCancelled. Signal on this PC is as it was before the move to {new}.")
    for line in ops.stayed_off:
        ctx.say(f"  {line}")
    if peer is None:
        ctx.say(f"{new} wasn't told. If it shows a move from this PC, run `{FLEET} cancel` there.")
    if words:
        ctx.say(words)


def _reach(ctx: Context, ops: Departing, departure: Departure) -> Client | None:
    """The new PC, if the owner has its command running and types the code."""
    new = departure.peer_name
    ctx.say(f"If `{FLEET} migrate --new` is running on {new}, type the code it shows.")
    code = ctx.ask(f"The code on {new} (or just Enter to go on without it): ").strip()
    if not code:
        return None
    try:
        pcs = ctx.net.my_other_pcs()
        pc = next(p for p in pcs if p.id == departure.peer_id or p.name == new)
        connection = Connection(ctx.net, pc, code)
        connection.open()
    except StopIteration:
        ctx.say(f"Tailscale doesn't list {new}.")
        return None
    except (FleetError, OSError, http.client.HTTPException) as error:
        ctx.say(f"Couldn't reach {new}: {error}")
        return None
    return Client(connection, ops)


def _oath(ctx: Context, other: str) -> Oath:
    ctx.say(f"\nThis is only for when {other} is gone for good: dead, wiped or lost.")
    ctx.say(f"If {other} runs Signal again afterwards, two PCs act as you, and rooms breaks.")
    name = ctx.ask(f"Type the other PC's name ({other}): ")
    sentence = ctx.ask(f"Type exactly: {OATH}\n> ")
    return Oath(name, sentence)


def take_back_here(ctx: Context) -> None:
    """The old PC is Signal again.

    Raises:
        Refused: not this side or this phase, or the oath is wrong.
    """
    ops = Departing(ctx, "this PC")
    departure = ops.load()
    if departure is None:
        raise Refused("there is no handed over move to take back; see `fleet cancel`")
    ops.other = departure.peer_name
    screens.last_seen(ctx, departure.peer_name, departure.peer_id)
    words = take_back(ops, _oath(ctx, departure.peer_name))
    tidy_refs(ctx.paths, ctx.say)
    ctx.say("\nTaken back: this PC is your Signal again.")
    ctx.say("Rooms stay on hold until this PC has caught up with the other members.")
    for line in ops.stayed_off:
        ctx.say(f"  {line}")
    if words:
        ctx.say(words)


def finish_alone_here(ctx: Context) -> None:
    """The new PC takes over without the old one.

    Raises:
        Refused: it isn't ready, or the oath is wrong.
    """
    ops = Receiving(ctx)
    ops.machine.refuse_own_terminal()
    arrival = ops.load()
    if arrival is None:
        raise Refused(NO_MOVE)
    screens.last_seen(ctx, arrival.peer_name, arrival.peer_id)
    finish_alone(Arriving(ops), _oath(ctx, arrival.peer_name))
    ops.clear_staging()
    screens.taken_over(ctx, arrival.peer_name, arrival.held, ops.stayed_off)
    ctx.say(f"If {arrival.peer_name} ever turns up again, don't run Signal on it.")
