"""Send the owner's typed messages to main (or another agent) through the sessions daemon.

Each request shows at once as a "you" message (with `agent` when it went to a
named agent), then a `delivery` event says what the daemon did with it. That event has
its own id, `messageId` naming the message, and the same `agent`, so a private one's
is kept off disk and the phone. It is `sent` (the agent took it now),
`queued` (it was busy; it waits its turn, and `turnId` names the turn) or
`failed`. Delivery runs in the background so the send routes answer 202 straight
away. Every request gets exactly one delivery event, even when something
unexpected breaks, so the page never waits on it forever. A queued message the
daemon later drops (the agent stopped or crashed first; its `dropped` event)
gets a second delivery, `failed`. Buttons don't come here: server/action_runner.py
runs them.
"""

import asyncio
import logging
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from typing import Any

from signal_console.agents import ConsoleRequest, DaemonError, MainChat
from signal_console.server.events import EventHub, new_event_id, now_iso

# Shown for a bug rather than a known failure; the details go to the server log.
UNEXPECTED_ERROR = "The console hit an unexpected error sending this; see the server log."
# Queued turns remembered for a later `dropped` event; the oldest are forgotten past this.
MAX_QUEUED_TURNS = 200
# Why the daemon dropped a queued message, by its `dropped` reason, in the page's words.
DROPPED_REASONS = {
    "stopped": "Not sent: the agent was stopped before it got to this message.",
    "crashed": "Not sent: the agent crashed before it got to this message.",
    "send_failed": "Not sent: the daemon couldn't pass this message to the agent.",
}
DROPPED_OTHER = "Not sent: the agent never got to this message."

# Sends text to an agent (None: main), Stop & send when the flag is set;
# returns the daemon's `{turn_id, queued}` reply.
SendToAgent = Callable[[str, str | None, bool], Awaitable[dict[str, Any]]]

log = logging.getLogger(__name__)


class Dispatcher:
    """Turns typed messages into messages to agents and feed events."""

    def __init__(self, events: EventHub, send: SendToAgent | None = None) -> None:
        """Wire the dispatcher.

        Args:
            events: Where the "you" message and the delivery result go.
            send: Sends text to an agent; default MainChat(), tests pass one aimed at a fake daemon.
        """
        self._events = events
        self._send = send or MainChat().send
        # Strong references, so running deliveries aren't garbage-collected.
        self._deliveries: set[asyncio.Task[None]] = set()
        # turn id -> the delivery's messageId and agent, for queued messages a `dropped`
        # event may fail later.
        self._queued: OrderedDict[str, dict[str, str]] = OrderedDict()

    def submit(self, request: ConsoleRequest) -> str:
        """Show the request as the owner's message and start delivering it.

        Args:
            request: What to show, what to send, and to which agent.

        Returns:
            The message id, which the matching `delivery` event gives as `messageId`.
        """
        message_id = new_event_id()
        message = {
            "id": message_id,
            "role": "you",
            "text": request.display_text,
            "at": now_iso(),
            "kind": "chat",
        }
        if request.via is not None:
            message["via"] = request.via  # e.g. "phone", so the feed can tell
        if request.agent is not None:
            message["agent"] = request.agent
        self._events.publish("message", message)
        task = asyncio.create_task(self._deliver(message_id, request))
        self._deliveries.add(task)
        task.add_done_callback(self._finish)
        return message_id

    def fail_dropped(self, turn_ids: list[str], reason: str) -> None:
        """Mark the deliveries of queued messages the daemon dropped as failed.

        Args:
            turn_ids: The dropped turns (from the daemon's `dropped` event).
            reason: The daemon's reason: stopped, crashed or send_failed.
        """
        error = DROPPED_REASONS.get(reason, DROPPED_OTHER)
        for turn_id in turn_ids:
            about = self._queued.pop(turn_id, None)
            if about is None:
                continue  # Not a console message (voice, texts), or long forgotten.
            delivery = {"id": new_event_id(), **about, "turnId": turn_id}
            self._events.publish("delivery", delivery | {"status": "failed", "error": error})

    async def _deliver(self, message_id: str, request: ConsoleRequest) -> None:
        about = {"messageId": message_id}
        if request.agent is not None:
            about["agent"] = request.agent
        delivery: dict[str, Any] = {"id": new_event_id(), **about}
        # A private agent's error may quote its text: the log gets the message id alone.
        is_private = self._events.is_private(request.agent)
        try:
            reply = await self._send(request.orchestrator_text, request.agent, request.stop)
            delivery |= {"status": "queued" if reply.get("queued") else "sent", "error": None}
            if reply.get("turn_id"):
                delivery["turnId"] = reply["turn_id"]
        except DaemonError as failure:
            error = failure.public_text()
        except Exception:
            log.error(
                "console message %s: delivery broke unexpectedly",
                message_id,
                exc_info=not is_private,
            )
            error = UNEXPECTED_ERROR
        else:
            error = None
        if error is not None:
            said = "(private)" if is_private else error
            log.warning("console message %s not delivered: %s", message_id, said)
            delivery |= {"status": "failed", "error": error}
        elif delivery["status"] == "queued" and "turnId" in delivery:
            self._remember_queued(delivery["turnId"], about)
        self._events.publish("delivery", delivery)

    def _remember_queued(self, turn_id: str, about: dict[str, str]) -> None:
        # shortcut: bounded by count, not cleared when the turn runs; fine at 200 a session.
        self._queued[turn_id] = about
        while len(self._queued) > MAX_QUEUED_TURNS:
            self._queued.popitem(last=False)

    def _finish(self, task: asyncio.Task[None]) -> None:
        self._deliveries.discard(task)
        # Retrieve any exception (e.g. from publishing the result), so it's logged
        # here rather than as "Task exception was never retrieved" at shutdown.
        if not task.cancelled() and task.exception() is not None:
            log.error("console delivery task failed", exc_info=task.exception())
