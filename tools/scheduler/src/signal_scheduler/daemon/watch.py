"""EventWatch: fires event-triggered items, from posted events and from polls.

Events arrive on a thread-safe queue: the sessions daemon's agent events (the feed thread
posts them), the executor's "item_done" (chaining) and "run_ended" (a background command
ended). Each tick drains the queue and offers every event to each unpaused item whose
kind subscribes (TriggerKind.match), and polls each unpaused polled item whose beat
(checked(spec)["minutes"]) has come round, with its memory from the last poll.

Every fired event then goes the same way: a key the item has already seen counts once
(the newest MAX_SEEN_KEYS are kept), a chain past MAX_CHAIN_LINKS, or an agent event whose
action would wake that same agent (self-feeding, resolved from the event's role and id),
is logged as skipped, and the rest run through the executor's guards (cooldown
included) with the event's payload and title.
"""

import logging
import queue
from collections.abc import Callable
from datetime import datetime, timedelta

from signal_scheduler.client import ToolResult, ToolRunner
from signal_scheduler.daemon.execute import DaemonDeps, Executor, Job, describe_trigger
from signal_scheduler.daemon.run_state import RunState
from signal_scheduler.guards import Facts
from signal_scheduler.history import event_part
from signal_scheduler.triggers import (
    MAX_CHAIN_LINKS,
    Fired,
    PollContext,
    Polled,
    PollError,
    TriggerKind,
    trigger_kind,
)
from signal_scheduler.triggers.signal import self_feeding_error

log = logging.getLogger(__name__)

MAX_SEEN_KEYS = 50
AGENT_EVENTS = frozenset({"agent_finished", "agent_approval"})


class EventWatch:
    """The event side of the daemon's tick."""

    def __init__(self, deps: DaemonDeps, state: RunState) -> None:
        """Args: deps: the daemon's dependencies; state: its run memory."""
        self._deps = deps
        self._state = state
        self._events: queue.SimpleQueue[dict] = queue.SimpleQueue()
        self.executor = Executor(deps, state, self.post)

    def post(self, event: dict) -> None:
        """Queue one event for the next tick (safe from any thread)."""
        self._events.put(event)

    def tick(self, items: list[dict], now: datetime, facts: Facts) -> None:
        """Poll the due polled items, then take every queued event.

        Raises:
            OSError: The run memory couldn't be saved.
        """
        live = [item for item in items if not item.get("paused")]
        run_tool = _shared_answers(self._deps.run_tool)
        for item in live:
            self._poll_if_due(item, now, facts, run_tool)
        while True:
            try:
                event = self._events.get_nowait()
            except queue.Empty:
                return
            if event.get("type") == "run_ended":
                self.executor.finish(event, now)
                self._state.save()  # the run's failure count
                continue
            for item in live:
                self._offer(item, event, now, facts)

    def _offer(self, item: dict, event: dict, now: datetime, facts: Facts) -> None:
        kind = _event_kind(item)
        if kind is None or kind.match is None:
            return
        try:
            fired = kind.match(item["trigger"], event)
        except Exception:
            # One kind's bug mustn't stop the others; the trace goes to the log.
            log.exception("the %s trigger failed on a %s event", kind.name, event.get("type"))
            return
        if fired is not None:
            self._fire(item, fired, now, facts, _feeds_itself(item, event))

    def _poll_if_due(self, item: dict, now: datetime, facts: Facts, run_tool: ToolRunner) -> None:
        kind = _event_kind(item)
        if kind is None or kind.poll is None:
            return
        watch = self._state.watch(item["id"])
        if not self._is_due(kind, item, watch, now):
            return
        memory = watch.get("memory", {})
        polled = self._poll(
            kind,
            item,
            PollContext(run_tool, now, memory, self._deps.settings, self._deps.state_dir),
        )
        watch = {**watch, "checked_at": now.isoformat()}
        if polled is not None:
            watch["memory"] = polled.memory
        self._state.set_watch(item["id"], watch)
        self._state.save()
        for fired in polled.fired if polled else []:
            self._fire(item, fired, now, facts)

    def _is_due(self, kind: TriggerKind, item: dict, watch: dict, now: datetime) -> bool:
        """True when the item has never been polled, or its beat has come round."""
        try:
            checked_at = datetime.fromisoformat(watch["checked_at"])
        except (KeyError, TypeError, ValueError):
            return True
        minutes = self._deps.settings.min_interval_minutes
        if kind.checked is not None:
            minutes = max(minutes, kind.checked(item["trigger"]).get("minutes", minutes))
        return now - checked_at >= timedelta(minutes=minutes)

    def _poll(self, kind: TriggerKind, item: dict, context: PollContext) -> Polled | None:
        """One poll; None (logged) when it couldn't look, so its memory stays as it was."""
        try:
            return kind.poll(item["trigger"], context)
        except PollError as error:
            log.warning("couldn't check %s's trigger: %s", item["id"], error)
        except Exception:
            log.exception("the %s trigger's poll crashed on %s", kind.name, item["id"])
        return None

    def _fire(
        self, item: dict, fired: Fired, now: datetime, facts: Facts, refused: str | None = None
    ) -> None:
        """Run the item for one fired event, unless it's a repeat, a chain too long, or
        `refused` (a skip reason, logged once per event)."""
        watch = self._state.watch(item["id"])
        seen = watch.get("seen", [])
        if fired.key in seen:
            return
        self._state.set_watch(item["id"], {**watch, "seen": [*seen, fired.key][-MAX_SEEN_KEYS:]})
        if fired.chain > MAX_CHAIN_LINKS:
            refused = f"a running chain stops after {MAX_CHAIN_LINKS} links"
        if refused:
            event = event_part(fired.title, fired.payload)
            self.executor.record(
                item["id"], describe_trigger(item), ("skipped", refused), now, event=event
            )
        else:
            job = Job(item, item["id"], item["id"], None, fired.payload, fired.title, fired.chain)
            self.executor.run(job, facts, now)
        self._state.save()


def _feeds_itself(item: dict, event: dict) -> str | None:
    """Skip words when the item's action would wake the very agent this event is about.

    The save-time check sees only the trigger's text ("main"); here the event names the
    agent, so main watched by its id, or any manager messaging the manager that finished,
    is caught too.
    """
    if event.get("type") not in AGENT_EVENTS:
        return None
    agent = "main" if event.get("role") == "main" else event.get("agent")
    error = self_feeding_error({"kind": event["type"], "agent": agent}, item["action"])
    return (
        f"it would feed itself: its action wakes {agent}, the agent it watches" if error else None
    )


def _event_kind(item: dict) -> TriggerKind | None:
    """The item's trigger kind if it's an event kind (no fixed run times), else None."""
    kind = trigger_kind(item["trigger"]["kind"])
    return kind if kind is not None and kind.next_runs is None else None


def _shared_answers(run_tool: ToolRunner) -> Callable[[str, list[str]], ToolResult]:
    """run_tool, answering a repeated command from the first answer within one tick (two
    items polling `setup status` start one process)."""
    answers: dict[tuple[str, ...], ToolResult] = {}

    def run(tool: str, args: list[str]) -> ToolResult:
        key = (tool, *args)
        if key not in answers:
            answers[key] = run_tool(tool, args)
        return answers[key]

    return run
