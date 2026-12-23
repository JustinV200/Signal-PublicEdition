"""AgentBridge: the sessions daemon's event stream, turned into the console's SSE feed (7.16, D8).

It subscribes with `client: console` and publishes every line it gets, in
order, as console events (translate.py) on the feed, and keeps the live view
a new page is sent (live_view.py). When the connection drops it subscribes
again, after RETRY_START_S doubling up to RETRY_MAX_S; the daemon then sends
its snapshot again, so pages get the tree and any messages they missed.

It also asks the daemon for the tree (and the full-auto and throttled-mode switches)
again after events that change it (state, context use, subagents), passes `dropped`
events to the dispatcher, and runs the viewer presence reports.
It publishes `daemon {up}` when the daemon starts or stops answering (false when a
subscription fails or ends, true at its first line), so Home can say the tree can't be read.
"""

import asyncio
import logging
from collections.abc import Callable
from typing import Any, Protocol

from signal_console.agents.bridge.live_view import LiveView
from signal_console.agents.bridge.presence import ViewerPresence
from signal_console.agents.bridge.translate import Event, console_events, scrub_tree
from signal_console.agents.client import DaemonClient, DaemonError, DaemonRefused

CLIENT_KIND = "console"
RETRY_START_S = 1.0
RETRY_MAX_S = 30.0
# Daemon events after which the tree is asked for again (they change a node's fields).
# "question" and "approval" count as unread messages in the daemon, so they refresh it too.
# "note": a new room mark and every "needs you" raise or clear arrive as one (rooms contract,
# Amendment 44), and nothing else says they happened.
# "throttled_mode": the mode changed, or an idle agent now waits for its turn.
TREE_EVENTS = frozenset(
    {
        "state",
        "ctx",
        "compacted",
        "subagent",
        "subagent_status",
        "question",
        "approval",
        "note",
        "throttled_mode",
    }
)
# A pause after each tree read, so a burst of events (subagent steps) costs one read, not dozens.
REFRESH_GAP_S = 0.25
# The inactive roll-up depends on the clock (a wait crossing into its window), so the tree is
# read again this often even when no event arrives.
TREE_TICK_S = 60.0

# What pages get while the daemon is too old to know throttled mode: they hide its switch.
NO_THROTTLED_MODE = {"on": None}

# Fails the deliveries of dropped queued turns: (turn_ids, reason).
OnDropped = Callable[[list[str], str], None]

log = logging.getLogger(__name__)


class EventSink(Protocol):
    """Where the bridge publishes (the server's EventHub)."""

    def publish(self, name: str, data: dict[str, Any]) -> None:
        """Send one event to every page."""
        ...

    def history(self) -> list[Event]:
        """The kept events, oldest first."""
        ...


class AgentBridge:
    """Follows the daemon's event stream and feeds the console's pages.

    Attributes:
        view: What a newly opened page is sent after the history (LiveView).
    """

    def __init__(
        self,
        client: DaemonClient,
        sink: EventSink,
        on_dropped: OnDropped,
        presence: ViewerPresence,
    ) -> None:
        """Wire the bridge.

        Args:
            client: The console's daemon client (tests pass a fake with call and subscribe).
            sink: Where console events go.
            on_dropped: Marks dropped queued messages' deliveries failed.
            presence: The viewer presence reporter, run alongside the stream.
        """
        self._client = client
        self._sink = sink
        self._on_dropped = on_dropped
        self._presence = presence
        self.view = LiveView()
        self._refresh_wanted = asyncio.Event()
        self._is_daemon_up: bool | None = None  # None until the first subscribe ends or answers
        self._last_tree: dict[str, Any] | None = None  # The tree last published by the refresh loop
        self._last_throttled: dict[str, Any] | None = None  # The mode last published

    async def run(self) -> None:
        """Follow the stream until cancelled, reconnecting whenever it drops."""
        async with asyncio.TaskGroup() as group:
            group.create_task(self._presence.run())
            group.create_task(self._refresh_loop())
            group.create_task(self._tick_loop())
            group.create_task(self._follow_forever())

    async def set_full_auto(self, is_on: bool) -> bool:
        """Turn local full auto on or off and tell every page.

        Returns:
            The switch's value after the change.

        Raises:
            DaemonError: The daemon is unreachable or refused.
        """
        result = await self._client.call("set_full_auto", {"on": is_on})
        if not isinstance(result, dict) or not isinstance(result.get("full_auto"), bool):
            raise DaemonError("the sessions daemon sent no full-auto value")
        self._publish(("full_auto", {"on": result["full_auto"]}))
        return result["full_auto"]

    async def throttled_mode(self, changes: dict[str, Any]) -> dict[str, Any]:
        """Change throttled mode (with no changes: read it) and tell every page.

        Args:
            changes: `on`, `agents`, both or neither, already checked.

        Returns:
            The daemon's {on, agents, working, waiting}.

        Raises:
            DaemonError: The daemon is unreachable or refused (an old one doesn't know the op).
        """
        view = await self._client.call("throttled_mode", changes)
        if not isinstance(view, dict) or not isinstance(view.get("on"), bool):
            raise DaemonError("the sessions daemon sent no throttled mode")
        self._publish_throttled(view)
        return view

    def refresh_tree(self) -> None:
        """Ask for the tree again soon (after the console changed a pin, a read mark or a close)."""
        self._refresh_wanted.set()

    async def _tick_loop(self) -> None:
        """Want a tree refresh every TREE_TICK_S."""
        while True:
            await asyncio.sleep(TREE_TICK_S)
            self._refresh_wanted.set()

    def _set_daemon_up(self, is_up: bool) -> None:
        """Tell the pages the daemon started or stopped answering; only on a change."""
        if self._is_daemon_up is is_up:
            return
        self._is_daemon_up = is_up
        if not is_up:
            self._last_tree = None  # A returning daemon republishes its tree.
            self._last_throttled = None
        self._publish(("daemon", {"up": is_up}))

    async def _follow_forever(self) -> None:
        delay_s = RETRY_START_S
        while True:
            if await self._follow_once():
                delay_s = RETRY_START_S  # It was connected: the next drop retries soon.
            await asyncio.sleep(delay_s)
            delay_s = min(delay_s * 2, RETRY_MAX_S)

    async def _follow_once(self) -> bool:
        """Read one subscription until it ends; True when it got at least one line.

        Tells the pages the daemon is up at the first line and down when it ends or fails
        (a shutdown's CancelledError is a BaseException, so it publishes nothing).
        """
        has_lines = False
        try:
            async for line in self._client.subscribe(CLIENT_KIND):
                if not has_lines:
                    self._set_daemon_up(True)
                has_lines = True
                self._take(line)
        except (DaemonError, OSError) as error:  # OSError: the connection broke mid-read
            log.warning("sessions daemon stream ended: %s; subscribing again", error)
        except Exception:
            # A bug here must not stop the console server (it runs in serve's gather).
            log.exception("the agent stream bridge broke; subscribing again")
        self._set_daemon_up(False)
        return has_lines

    def _take(self, line: dict[str, Any]) -> None:
        """Act on one daemon line: publish its console events, and note what it changes."""
        if not isinstance(line, dict):
            log.warning("skipped a sessions daemon line that isn't an object")
            return
        kind = line.get("type")
        try:
            if kind == "snapshot":
                self._presence.resend()  # A (re)started daemon has no presence report.
                self._refresh_wanted.set()  # For the full-auto switch.
            elif kind == "dropped":
                self._on_dropped(list(line["turn_ids"]), str(line.get("reason")))
            elif kind in TREE_EVENTS:
                if kind == "state":
                    self.view.agent_state_changed(line["agent"])
                self._refresh_wanted.set()
            self._publish_all(console_events(line))
        except (KeyError, TypeError, AttributeError) as error:
            log.warning("skipped a malformed %r line from the sessions daemon: %r", kind, error)

    def _publish_all(self, events: list[Event]) -> None:
        if any(name == "message" for name, _ in events):
            # Messages the feed already kept (a snapshot after a reconnect) aren't sent twice.
            kept = {data.get("id") for name, data in self._sink.history() if name == "message"}
            events = [
                event for event in events if event[0] != "message" or event[1]["id"] not in kept
            ]
        for event in events:
            self._publish(event)

    def _publish(self, event: Event) -> None:
        self.view.apply(*event)
        self._sink.publish(*event)

    def _publish_throttled(self, view: dict[str, Any]) -> None:
        """Tell the pages about throttled mode; only on a change."""
        if view != self._last_throttled:
            self._last_throttled = view
            self._publish(("throttled_mode", view))

    async def _read_throttled(self) -> None:
        """Read throttled mode for the pages; tell them when this daemon doesn't know it."""
        try:
            await self.throttled_mode({})
        except DaemonRefused:
            self._publish_throttled(NO_THROTTLED_MODE)

    async def _refresh_loop(self) -> None:
        """Ask for the tree and the switches when wanted; wants while asking make one more ask."""
        while True:
            await self._refresh_wanted.wait()
            self._refresh_wanted.clear()
            try:
                tree = scrub_tree(await self._client.call("tree"))
                full_auto = await self._client.call("set_full_auto")
                if tree is not None and tree != self._last_tree:
                    self._last_tree = tree
                    self._publish(("tree", {"tree": tree}))
                if isinstance(full_auto, dict):
                    self._publish(("full_auto", {"on": bool(full_auto.get("full_auto"))}))
                await self._read_throttled()
            except (DaemonError, OSError) as error:
                log.warning("couldn't read the agent tree: %s", error)
                continue
            except Exception:
                # A bug here must not stop the console server (it runs in serve's gather).
                log.exception("the agent tree refresh broke; waiting for the next one")
                continue
            await asyncio.sleep(REFRESH_GAP_S)
