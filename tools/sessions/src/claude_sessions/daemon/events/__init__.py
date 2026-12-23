"""Public API of claude_sessions.daemon.events: the event bus that streams every agent's output.

Sessions publish through an AgentPublisher; the subscribe op and background
services read through Subscriptions. Nothing here imports daemon.session, so
sessions can depend on it.
"""

from claude_sessions.daemon.events.bus import DEFAULT_MAX_QUEUED, EventBus
from claude_sessions.daemon.events.feed import feed_subscription
from claude_sessions.daemon.events.history import MessageHistory
from claude_sessions.daemon.events.publisher import (
    AgentPublisher,
    context_pct,
    new_turn_id,
)
from claude_sessions.daemon.events.snapshot import build_snapshot
from claude_sessions.daemon.events.subscription import Subscription
from claude_sessions.daemon.events.waiting import CONSOLE_CLIENT

__all__ = [
    "CONSOLE_CLIENT",
    "DEFAULT_MAX_QUEUED",
    "AgentPublisher",
    "EventBus",
    "MessageHistory",
    "Subscription",
    "build_snapshot",
    "context_pct",
    "feed_subscription",
    "new_turn_id",
]
