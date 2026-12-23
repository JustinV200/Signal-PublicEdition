"""`fleet migrate --new`: open the door, show the code, and take over when the old PC lets go."""

import threading
from collections.abc import Callable

from signal_fleet.cli import checks, screens
from signal_fleet.cli.context import FLEET, Context
from signal_fleet.cli.ops import NewInbox, Receiving, read_record
from signal_fleet.errors import FleetError, Refused
from signal_fleet.link import SERVE_PORT, Door, Gate, Routes, open_door
from signal_fleet.move import Arriving, Departure
from signal_fleet.move.arrival import OWN_IDENTITY

# The old PC has let go: what's left can be done here alone.
TAKING = ("released", "placed")
WAIT_S = 0.5


class _Watch:
    """What the old PC's requests did, for the thread that waits."""

    def __init__(self, routes: Routes, ops: Receiving, here: str) -> None:
        self.released, self.cancelled = threading.Event(), threading.Event()
        self.ops, self.here = ops, here
        for path, handle in list(routes.handlers.items()):
            routes.handlers[path] = self._told(handle)
        self._wrap(routes, "/v1/start", self._started)
        self._wrap(routes, "/v1/release", lambda answer: self.released.set())
        self._wrap(routes, "/v1/cancel", self._dropped)

    @staticmethod
    def _wrap(routes: Routes, path: str, after: Callable[[dict], None]) -> None:
        handle = routes.handlers[path]

        def handler(request):
            answer = handle(request)
            after(answer)
            return answer

        routes.handlers[path] = handler

    def _told(self, handle: Callable) -> Callable:
        """A request that fails here says why on this screen too, with this PC by name."""

        def handler(request):
            try:
                return handle(request)
            except FleetError as error:
                words = str(error).replace("this PC", self.here)
                self.ops.ctx.say(f"\nStopped: {words}")
                raise type(error)(words) from None

        return handler

    def _started(self, answer: dict) -> None:
        self.ops.other = self.ops.load().peer_name
        self.ops.ctx.say(f"\nPaired with {self.ops.other}. The move has started.")

    def _dropped(self, answer: dict) -> None:
        if answer.get("dropped") and self.ops.load() is None:
            self.cancelled.set()

    def wait(self) -> None:
        """Until a release or a cancel; Ctrl+C gets through."""
        while not (self.released.wait(WAIT_S) or self.cancelled.is_set()):
            pass


def migrate_new(ctx: Context) -> None:
    """Receive a move, or finish one.

    Raises:
        FleetError: it stopped; the words say how to go on.
    """
    me = ctx.net.me()
    ops = Receiving(ctx)
    ops.machine.refuse_own_terminal()
    arrival = ops.load()
    if arrival and arrival.phase == "done":
        ops.clear_staging()  # a run that died right after finishing left it, .env included
    departure = read_record(ctx.paths.departure, Departure)
    # Past the handover here, and not moved away again since.
    taken = departure is None and arrival is not None and arrival.phase in (*TAKING, "done")
    if not taken:
        _check(ctx, ops, departure, me.name)
    arriving = Arriving(ops)
    if arrival and arrival.phase in TAKING:
        _finish(ctx, ops, arriving)
    elif arrival is None or (arrival.phase == "done" and not ops.has_identity()):
        _confirm(ctx)
    try:
        _serve(ctx, ops, arriving, me, taken)
    except FleetError as error:
        raise type(error)(f"{error}\n\nRun `{FLEET} migrate --new` here again to go on.") from None


def _check(ctx: Context, ops: Receiving, departure: Departure | None, here: str) -> None:
    """
    Raises:
        Refused: this PC isn't the one to receive.
    """
    if departure and departure.phase not in ("moved", "finished"):
        raise Refused(
            f"a move from this PC to {departure.peer_name} is under way: finish it with "
            f"`{FLEET} migrate --old`, or `{FLEET} cancel`"
        )
    if ops.has_identity():
        raise Refused(OWN_IDENTITY.format(pc=here))
    checks.check_branch(ctx)
    # A move under way here has changed nothing yet, so the same checks hold on a rerun.
    checks.check_unchanged(ctx, here)


def _confirm(ctx: Context) -> None:
    ctx.say("\nThis PC will become your Signal.")
    ctx.say("- Signal is turned off here while the old PC copies, and on again at the end.")
    ctx.say("- A file here with the same name as one from the old PC is moved to")
    ctx.say("  tools/fleet/.state/replaced/. Nothing is deleted.")
    ctx.say("- Close every Claude Code window on this PC now.")
    while ctx.ask("Type `receive` to go on, or Ctrl+C to stop: ").strip() != "receive":
        pass


def _finish(ctx: Context, ops: Receiving, arriving: Arriving) -> None:
    arrival = ops.load()
    ops.other = arrival.peer_name
    ctx.say(f"\n{ops.other} has handed over. Taking over; don't close this window...")
    arriving.finish()
    ops.clear_staging()
    screens.taken_over(ctx, ops.other, arrival.held, ops.stayed_off)


def _show_code(ctx: Context, code: str) -> None:
    ctx.say(f"\n    The code for this move: {code}\n")
    ctx.say(f"On the old PC, run `{FLEET} migrate --old` and type this code when it asks.")


def _serve(ctx: Context, ops: Receiving, arriving: Arriving, me, taken: bool) -> None:
    """Keep the door open until the old PC releases or cancels."""
    listening = threading.Event()
    # A new code is shown only once the door is open: publishing it can take a minute, and a
    # code typed before then would find nothing there.
    gate = Gate(lambda code: _show_code(ctx, code) if listening.is_set() else None)
    routes = Routes(arriving, NewInbox(ops))
    watch = _Watch(routes, ops, me.name)
    door = Door(me, gate, routes, checks.head_of(ctx))
    arrival = ops.load()
    done = taken and arrival is not None and ops.load().phase == "done"
    with open_door(ctx.net, door):
        listening.set()
        ctx.say(f"Listening on your tailnet (port {SERVE_PORT}). Keep this window open.")
        _show_code(ctx, gate.code)
        if done:
            old = arrival.peer_name
            ctx.say(f"This PC has already taken over from {old}. Leave this open only if {old}")
            ctx.say("still has to hear it; otherwise press Ctrl+C. To receive a new move instead,")
            ctx.say("this PC must have no rooms identity of its own.")
        watch.wait()
        # The request that set the event still holds this until its answer is out.
        with door.changes:
            if watch.cancelled.is_set():
                _cancelled(ctx, ops)
            elif ops.load().phase in TAKING:
                _finish(ctx, ops, arriving)
            else:
                ctx.say(f"\n{ops.other} has heard it. Next here: `{FLEET} checklist`.")


def _cancelled(ctx: Context, ops: Receiving) -> None:
    ctx.say(f"\n{ops.other} cancelled the move. Nothing of it was kept, and Signal on this PC")
    ctx.say("is as it was before. You can close this window.")
    for line in ops.stayed_off:
        ctx.say(f"  {line}")
