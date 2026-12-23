"""as_kind_poll: runs a world poller under the daemon's poll contract (TriggerKind.poll).

The daemon (daemon/watch.py) calls `poll(spec, context)` on each polled item's beat with
a PollContext (run_tool, now, memory: {} the first time) and wants a Polled (the Fired
events and the memory to keep), or a PollError when it couldn't look. This maps that
onto a world poller: live Sources sharing the daemon's run_tool, memory {} read as "no
memory yet" (the baseline), an Event as one Fired (its title already sanitised, its
payload framed by the action runners), and a WorldError or a CLI error as a PollError.
"""

from collections.abc import Callable
from dataclasses import replace

from signal_scheduler.client import ToolCliError
from signal_scheduler.triggers.event import Fired, PollContext, Polled, PollError
from signal_scheduler.triggers.world.common import WorldError
from signal_scheduler.triggers.world.event import Event
from signal_scheduler.triggers.world.sources import Sources, live_sources

# (trigger spec, the poller's memory from last time or None, sources) -> (memory, event).
Poller = Callable[[dict, dict | None, Sources], tuple[dict, Event | None]]


def as_kind_poll(poller: Poller) -> Callable[[dict, PollContext], Polled]:
    """`poller` as a TriggerKind.poll."""

    def poll(spec: dict, context: PollContext) -> Polled:
        sources = replace(
            live_sources(context.now), run_tool=context.run_tool, state_dir=context.state_dir
        )
        try:
            memory, event = poller(spec, context.memory or None, sources)
        except (WorldError, ToolCliError) as error:
            raise PollError(str(error)) from error
        if event is None:
            return Polled([], memory)
        # One event per check at most; the poller already counts a repeat once, so the
        # key only needs to be unique to this check.
        key = f"{spec['kind']}:{context.now.isoformat()}"
        return Polled([Fired(key, event.title, event.payload)], memory)

    return poll
