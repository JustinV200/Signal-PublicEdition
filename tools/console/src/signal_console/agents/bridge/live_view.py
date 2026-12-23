"""LiveView: the agents' live state a newly opened page needs before the next daemon event.

The feed's history (server/events.py) replays whole messages and notes. What
isn't history is kept here from the events the bridge publishes: whether the
daemon answers, the newest agent tree, the full-auto and throttled-mode switches, each agent's part
still streaming, and the approval cards and questions still waiting. `replay()` gives them
to each new SSE stream.
"""

import time
import uuid
from typing import Any

from signal_console.agents.bridge.translate import Event

# A card older than this is past the daemon's 120 s approval timeout (denied), so it's not replayed.
APPROVAL_STALE_S = 130.0
# Same for a question: the daemon skips it after 15 minutes (900 s), so 930 s is safely past that.
# Both hard-code the daemon's default timeouts (approval 120 s, question_timeout_s 900 s)
# plus a margin; change them here, and in server/routes/desktop/events.py, if those settings change.
QUESTION_STALE_S = 930.0


class LiveView:
    """What a new page is sent after the history, kept up to date event by event."""

    def __init__(self) -> None:
        """Start empty: no tree, full auto unknown, nothing streaming or waiting."""
        self._daemon: Event | None = None
        self._tree: Event | None = None
        self._full_auto: Event | None = None
        self._throttled_mode: Event | None = None
        self._streaming: dict[
            str, dict[str, Any]
        ] = {}  # agent id -> {agent, messageId, part, text}
        self._approvals: dict[str, tuple[float, Event]] = {}  # approval id -> (seen at, event)
        self._questions: dict[str, tuple[float, Event]] = {}  # question id -> (seen at, event)

    def apply(self, name: str, data: dict[str, Any]) -> None:
        """Take one published event into account.

        Args:
            name: The console event's name.
            data: Its data, as published.
        """
        if name == "daemon":
            self._daemon = (name, data)
        elif name == "tree":
            self._tree = (name, data)
        elif name == "full_auto":
            self._full_auto = (name, data)
        elif name == "throttled_mode":
            self._throttled_mode = (name, data)
        elif name in ("streaming", "delta"):
            self._grow(name, data)
        elif name == "message" and "agent" in data:
            self._streaming.pop(data["agent"], None)  # The whole message replaces the part.
        elif name == "approval":
            self._approvals[data["id"]] = (time.monotonic(), (name, data))
        elif name == "approval_resolved":
            self._approvals.pop(data["approvalId"], None)
        elif name == "question":
            self._questions[data["id"]] = (time.monotonic(), (name, data))
        elif name == "question_resolved":
            self._questions.pop(data["questionId"], None)

    def agent_state_changed(self, agent: str) -> None:
        """An agent changed state: nothing of its reply is mid-stream any more."""
        self._streaming.pop(agent, None)

    def replay(self) -> list[Event]:
        """The daemon's up/down, tree, switches, streaming parts, waiting cards and questions.

        These go to a new stream.

        Each streaming part gets a fresh id: a reconnecting page has already seen
        (and would drop) an earlier one, but needs the text it missed meanwhile.
        """
        fresh_after = time.monotonic() - APPROVAL_STALE_S
        # Cards whose resolved event never came (a dropped daemon connection) are forgotten.
        self._approvals = {
            key: value for key, value in self._approvals.items() if value[0] >= fresh_after
        }
        question_fresh_after = time.monotonic() - QUESTION_STALE_S
        self._questions = {
            key: value for key, value in self._questions.items() if value[0] >= question_fresh_after
        }
        whole = (self._daemon, self._tree, self._full_auto, self._throttled_mode)
        events = [event for event in whole if event is not None]
        events += [
            ("streaming", {"id": uuid.uuid4().hex, **part}) for part in self._streaming.values()
        ]
        events += [event for _, event in self._approvals.values()]
        events += [event for _, event in self._questions.values()]
        return events

    def _grow(self, name: str, data: dict[str, Any]) -> None:
        """A `streaming` event sets the agent's part; a `delta` grows it (or starts the next)."""
        agent, part = data["agent"], (data["messageId"], data["part"])
        current = self._streaming.get(agent)
        if (
            name == "delta"
            and current is not None
            and (current["messageId"], current["part"]) == part
        ):
            current["text"] += data["text"]
            return
        # A copy: the published event's dict must never change after it was sent.
        fields = {"messageId": data["messageId"], "part": data["part"], "text": data["text"]}
        if data.get("private"):
            fields["private"] = True
        self._streaming[agent] = {"agent": agent, **fields}
