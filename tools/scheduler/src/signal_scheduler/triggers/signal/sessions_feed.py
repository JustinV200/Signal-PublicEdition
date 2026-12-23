"""The sessions daemon's event stream, turned into the agent triggers' events.

follow_sessions() runs on its own thread in the scheduler daemon: it subscribes (the
sessions `subscribe` op, as client "other"), reads every line through an AgentWatcher and
posts what it finds to the daemon, reconnecting after RECONNECT_S when the stream ends or
the sessions daemon is down. The stream sends a `snapshot` line with the agent tree first,
then live events: per agent `state` {state, error}, `approval` {id, tool, description...}.

- "An agent finishes" is its `state` going from busy (working, awaiting permission) to
  ready (idle, or error when the turn failed). A repeated idle has no busy state before
  it, so it fires nothing; the key also names the connection and the event's seq, so a
  line sent twice counts once.
- "An agent needs approval" is an `approval` event, keyed by the approval's id.
"""

import logging
import secrets
import threading
from collections.abc import Callable, Iterable

from signal_scheduler.client import DaemonClient, DaemonError

log = logging.getLogger(__name__)

RECONNECT_S = 30.0
CLIENT_KIND = "other"
BUSY_STATES = frozenset({"working", "awaiting_permission"})
READY_STATES = frozenset({"idle", "error"})
CONNECTION_ID_HEX_BYTES = 4

# Posts one event to the daemon (thread-safe).
Post = Callable[[dict], None]


class AgentWatcher:
    """Reads one subscription's lines and returns the agent events they mean."""

    def __init__(self, ask_tree: Callable[[], object]) -> None:
        """Args: ask_tree: returns the sessions daemon's agent tree (its `tree` op), asked
        when an event names an agent the snapshot didn't have (a new manager)."""
        self._ask_tree = ask_tree
        self._connection = secrets.token_hex(CONNECTION_ID_HEX_BYTES)
        self._states: dict[str, str] = {}
        self._agents: dict[str, dict] = {}

    def read(self, line: dict) -> list[dict]:
        """The agent events one stream line means (most lines mean none)."""
        kind = line.get("type")
        if kind == "snapshot":
            self._learn(line.get("tree"), with_states=True)
            return []
        agent = line.get("agent")
        if not isinstance(agent, str):
            return []
        if kind == "state":
            return self._state(agent, line)
        if kind == "approval" and isinstance(line.get("id"), str):
            fields = {key: line.get(key) for key in ("repo", "tool", "description")}
            return [self._event("agent_approval", agent, f"approval:{line['id']}", fields)]
        return []

    def _state(self, agent: str, line: dict) -> list[dict]:
        before, now = self._states.get(agent), line.get("state")
        if not isinstance(now, str):
            return []  # A malformed line says nothing about the agent.
        self._states[agent] = now
        if before not in BUSY_STATES or now not in READY_STATES:
            return []
        key = f"finished:{agent}:{self._connection}:{line.get('seq')}"
        fields = {"state": now, "error": line.get("error")}
        return [self._event("agent_finished", agent, key, fields)]

    def _event(self, kind: str, agent: str, key: str, fields: dict) -> dict:
        if agent not in self._agents:
            self._refresh()
        known = self._agents.get(agent, {})
        who = {"role": known.get("role"), "name": known.get("name")}
        return {"type": kind, "agent": agent, "key": key, **who, **fields}

    def _refresh(self) -> None:
        try:
            self._learn(self._ask_tree(), with_states=False)
        except DaemonError as error:
            log.warning("couldn't ask the sessions daemon for its agent tree: %s", error)

    def _learn(self, tree: object, with_states: bool) -> None:
        """Remember each agent's role and name (and, from a snapshot, its state)."""
        for node in _nodes(tree):
            agent = node.get("id")
            if not isinstance(agent, str) or node.get("is_private"):
                continue  # A private agent's name never reaches a schedule.
            self._agents[agent] = {"role": node.get("role"), "name": node.get("name")}
            if with_states and isinstance(node.get("state"), str):
                self._states[agent] = node["state"]


def _nodes(tree: object) -> Iterable[dict]:
    """Main's node and every manager's from a `tree` answer ({"main", "managers"})."""
    if not isinstance(tree, dict):
        return []
    managers = tree.get("managers") if isinstance(tree.get("managers"), list) else []
    nodes = [tree.get("main"), *managers]
    return [node for node in nodes if isinstance(node, dict)]


def follow_sessions(client: DaemonClient, post: Post, stop: threading.Event) -> None:
    """Follow the sessions daemon's stream until `stop` is set, posting agent events.

    A sessions daemon that is down is logged once, then retried every RECONNECT_S. Any
    other error (a line this code can't handle, a bug) is logged with its trace and the
    stream reconnects the same way, so one bad line never ends the agent triggers.
    """
    was_down = False
    while not stop.is_set():
        watcher = AgentWatcher(lambda: client.call("tree"))
        try:
            for line in client.stream("subscribe", {"client": CLIENT_KIND}):
                was_down = False
                for event in watcher.read(line):
                    post(event)
        except DaemonError as error:
            if not was_down:
                log.warning("agent triggers wait for the sessions daemon: %s", error)
            was_down = True
        except Exception:
            log.exception("the sessions event feed failed; reconnecting")
        stop.wait(RECONNECT_S)
