"""A cluster of installs whose nodes each have a PresenceService and RoomChat, on a fake clock."""

import time
from collections.abc import Callable
from types import SimpleNamespace

import pytest
from fakes.sync_cluster import Cluster, ClusterFactory

from signal_rooms.chat import RoomChat
from signal_rooms.presence import PresenceService


class Clock:
    """A clock tests move by hand."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class Presence:
    """A cluster plus, per install, `service[name]`, `chat[name]` and the frames it sent."""

    def __init__(self, cluster: Cluster, clock: Clock) -> None:
        self.cluster, self.clock = cluster, clock
        self.room = cluster.room_id
        self.chat: dict[str, RoomChat] = {}
        self.service: dict[str, PresenceService] = {}
        self.sent: dict[str, list[tuple[str, bytes]]] = {}
        self.node = SimpleNamespace(**{n: c.install.link.node_id for n, c in cluster.nodes.items()})
        for name, node in cluster.nodes.items():
            self._add(name, node)

    def _add(self, name: str, node) -> None:
        state_dir, key = node.install.state_dir, node.install.identity.identity_public_key
        chat = RoomChat(lambda: node.engine.content, state_dir, key, node.engine.rooms.get)
        service = PresenceService(
            lambda: node.engine, lambda: chat, state_dir, key, self.clock, self.clock
        )
        service.register(node.engine)
        self.chat[name], self.service[name] = chat, service
        sent = self.sent[name] = []
        send = node.install.link.send

        def record(target, frame, *args, **kwargs):
            sent.append((target, frame))
            return send(target, frame, *args, **kwargs)

        node.install.link.send = record

    @staticmethod
    def wait(probe: Callable[[], object], timeout_s: float = 5.0) -> None:
        """Wait for the outbox and inbox threads; fails the test when `probe` stays false."""
        deadline = time.monotonic() + timeout_s
        while not probe():
            assert time.monotonic() < deadline, "timed out"
            time.sleep(0.01)

    def key(self, name: str) -> str:
        return self.service[name].own_key

    def drain(self, *names: str) -> None:
        """Wait until those installs have nothing left to send."""
        for name in names or self.service:
            self.wait(lambda name=name: not self.service[name].outbox._busy)

    def meet(self) -> None:
        """A heartbeat from everyone, so all see each other online."""
        for service in self.service.values():
            service.tick()
        self.drain()

    def frames(self, name: str, frame_type: str) -> list[tuple[str, bytes]]:
        return [f for f in self.sent[name] if f'"t":"{frame_type}"'.encode() in f[1]]


@pytest.fixture
def presence(tmp_path):
    """`presence(names="abc")`: a settled room with presence running on every install."""
    factory = ClusterFactory(tmp_path)
    made: list[Presence] = []

    def make(names: str = "abc") -> Presence:
        cluster = factory.make(names)
        cluster.settle()
        made.append(Presence(cluster, Clock()))
        return made[-1]

    yield make
    for one in made:
        for service in one.service.values():
            service.outbox.close()
    factory.close()
