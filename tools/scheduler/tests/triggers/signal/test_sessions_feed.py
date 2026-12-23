"""The sessions feed thread survives a bad line or a bug and reconnects (k06 review #1)."""

import threading

from signal_scheduler.client import DaemonError
from signal_scheduler.triggers.signal import sessions_feed

TREE = {"managers": [{"id": "mgr-1", "role": "manager", "name": "Docs", "state": "working"}]}
SNAPSHOT = {"type": "snapshot", "tree": TREE}


class FakeClient:
    """Two connections: the first sends a malformed line then breaks with a bug; the
    second reports mgr-1 finishing, then the test stops the feed."""

    def __init__(self, stop: threading.Event) -> None:
        self.stop = stop
        self.connections = 0

    def call(self, op: str, args=None):
        return TREE

    def stream(self, op: str, args=None):
        self.connections += 1
        yield SNAPSHOT
        if self.connections == 1:
            yield {"type": "state", "agent": "mgr-1", "seq": 1, "state": ["x"]}
            raise RuntimeError("a bug in the reader")
        yield {"type": "state", "agent": "mgr-1", "seq": 2, "state": "idle"}
        self.stop.set()
        raise DaemonError("the sessions daemon ended the stream")


def test_a_malformed_line_or_a_bug_reconnects_instead_of_ending_the_feed(monkeypatch) -> None:
    monkeypatch.setattr(sessions_feed, "RECONNECT_S", 0)
    stop = threading.Event()
    client = FakeClient(stop)
    posted: list[dict] = []

    sessions_feed.follow_sessions(client, posted.append, stop)

    assert client.connections == 2
    assert [(event["type"], event["agent"]) for event in posted] == [("agent_finished", "mgr-1")]
