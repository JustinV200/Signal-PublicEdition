"""EventBus: fans every agent's events out to all subscribers, without ever waiting on one.

Sessions publish (through AgentPublisher); the subscribe op and background
services subscribe. publish() is synchronous: it stamps the event with its
agent's next sequence number, feeds the MessageHistory used for snapshots, and
offers it to each subscription, dropping any whose queue is full. So a slow
subscriber is dropped and never blocks a session.
"""

import logging
from collections.abc import Callable, Iterable
from typing import Any

from claude_sessions.daemon.events.history import MessageHistory
from claude_sessions.daemon.events.subscription import Subscription
from claude_sessions.daemon.events.waiting import WaitingRequests

logger = logging.getLogger(__name__)

# Unread live events a subscriber may hold before it is dropped. A long reply
# streams a few hundred deltas, so a reader that keeps up never gets near this.
DEFAULT_MAX_QUEUED = 2000


class EventBus:
    """Every agent's events, numbered per agent, for any number of subscribers.

    Attributes:
        history: The recent messages a new subscriber's snapshot shows.
        waiting: The approvals and questions nobody has answered yet.
    """

    def __init__(self) -> None:
        """Start with no subscribers and every agent at sequence number 0."""
        self.history = MessageHistory()
        self.waiting = WaitingRequests()
        # Private agents (daemon.private): their events are marked, and kept from
        # subscribers that don't see them.
        self.private_ids: set[str] = set()
        # The owner's named managers: their events are marked, so the console knows whose tool
        # calls it may show.
        self.named_ids: set[str] = set()
        self._last_seqs: dict[str, int] = {}
        self._subscriptions: set[Subscription] = set()
        self._observers: list[Callable[[dict[str, Any]], None]] = []

    def add_observer(self, observer: Callable[[dict[str, Any]], None]) -> None:
        """Call observer with every published event, synchronously, before subscribers see it.

        An observer that raises is logged and does not stop the publish.
        """
        self._observers.append(observer)

    def publish(
        self, agent_id: str, turn_id: str | None, kind: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        """Stamp one event and offer it to every subscriber. Never waits.

        Args:
            agent_id: The agent it belongs to.
            turn_id: The prompt's turn it belongs to, or None (a turn the agent
                started itself, or no turn).
            kind: The event type, e.g. "delta", "message", "state".
            payload: The type's own fields; must not use the envelope's keys.

        Returns:
            The event: {"type", "agent", "seq", "turn_id", **payload}, and "private" or
            "named" (True) for such an agent's.
        """
        seq = self._last_seqs.get(agent_id, 0) + 1
        self._last_seqs[agent_id] = seq
        event = {"type": kind, "agent": agent_id, "seq": seq, "turn_id": turn_id, **payload}
        is_private = agent_id in self.private_ids
        if is_private:
            event["private"] = True
        if agent_id in self.named_ids:
            event["named"] = True
        self.history.add(event)
        self.waiting.add(event)
        for observer in self._observers:
            try:
                observer(event)
            except Exception:
                logger.exception("A bus observer failed on a %s event", kind)
        for subscription in list(self._subscriptions):
            if is_private and not subscription.sees_private:
                continue
            if not subscription.offer(event) and subscription.is_dropped:
                logger.warning("Dropped a slow %s subscriber", subscription.client)
        return event

    def subscribe(
        self,
        client: str,
        snapshot: Iterable[dict[str, Any]] = (),
        max_queued: int = DEFAULT_MAX_QUEUED,
        *,
        sees_private: bool = True,
    ) -> Subscription:
        """Add a subscriber that gets every event published from now on.

        Build the snapshot and subscribe without awaiting in between, so no
        event falls between the two.

        Args:
            client: Who subscribes (see Subscription.client).
            snapshot: Lines it reads before the live events.
            max_queued: Unread events it may hold before it is dropped.
            sees_private: False for a subscriber that may pass text on (another program).

        Returns:
            The subscription; close() it when done.
        """
        subscription = Subscription(client, snapshot, max_queued, self._subscriptions.discard)
        subscription.sees_private = sees_private
        self._subscriptions.add(subscription)
        return subscription

    def forget(self, agent_id: str) -> None:
        """Drop a removed agent's sequence number and history (its id is never reused)."""
        self._last_seqs.pop(agent_id, None)
        self.private_ids.discard(agent_id)
        self.named_ids.discard(agent_id)
        self.history.forget(agent_id)
        self.waiting.forget(agent_id)

    def last_seq(self, agent_id: str) -> int:
        """The agent's newest sequence number (0 before its first event)."""
        return self._last_seqs.get(agent_id, 0)
