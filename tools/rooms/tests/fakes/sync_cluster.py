"""A cluster of installs on a fake network, each with a SyncEngine and an inbox thread.

Shared by the sync tests and the code/bundle tests. `ClusterFactory(tmp_path).make(names)` gives a
room owned by the first install with the others joined (real signatures, real ROOM_RULES). Tests
drive the engines with `cluster.tick(name)` (a fake clock jump) or `engine.pull(...)`. "Offline"
removes the install from the network and stops its inbox, like a powered-off PC.
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fakes.fake_link import FakeNetwork, Install, make_install
from fakes.sync_room import RoomLog, Signer, register, signer_of

from signal_rooms.sync import InboxLoop, SyncEngine

CYCLE_JUMP = 100.0  # a tick this far ahead of the last one starts a full cycle


class FakePairing:
    """What the inbox loop and the engine need of the pairing host."""

    def __init__(self) -> None:
        self.paired_nodes: dict[str, str] = {}
        self.seen: list[dict] = []

    def paired(self) -> dict[str, str]:
        return dict(self.paired_nodes)

    def handle(self, item: dict) -> bytes:
        self.seen.append(item)
        return b'{"v":1,"ok":true,"b":{}}'


@dataclass
class Node:
    """One install: identity, engine, fake pairing and the thread running its inbox loop."""

    install: Install
    signer: Signer
    engine: SyncEngine
    pairing: FakePairing
    clock: float = 0.0
    fed: int = 0  # how many of the RoomLog's entries this node was given
    _stop: threading.Event = field(default_factory=threading.Event)
    _thread: threading.Thread | None = None

    @property
    def room(self) -> Any:
        return self.engine.rooms.all()[0]

    def start_inbox(self) -> None:
        self._stop = threading.Event()
        loop = InboxLoop(lambda: self.install.link, self.engine, lambda: self.pairing, 50)
        self._thread = threading.Thread(target=loop.run, args=(self._stop,), daemon=True)
        self._thread.start()

    def stop_inbox(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(5)


class Cluster:
    """Member installs, optional stranger installs, and the room's signed log."""

    def __init__(self, network: FakeNetwork, log: RoomLog, nodes: dict[str, Node]) -> None:
        self.network, self.log, self.nodes = network, log, nodes
        self.room_id = log.room

    def __getitem__(self, name: str) -> Node:
        return self.nodes[name]

    def tick(self, name: str, jump: float = CYCLE_JUMP) -> None:
        """Step `name`'s ticker `jump` seconds on (a big jump starts a cycle of pulls)."""
        node = self.nodes[name]
        node.clock += jump
        node.engine.ticker.step(node.clock)

    def settle(self, rounds: int = 2) -> None:
        """Full cycles on every member node, so admission and logs are in step."""
        for _ in range(rounds):
            for name, node in self.nodes.items():
                if node.engine.rooms.all():
                    self.tick(name)

    def open_doors(self) -> None:
        """Admit every other node on every link, without running a cycle."""
        for name, node in self.nodes.items():
            others = {o.install.link.node_id for n, o in self.nodes.items() if n != name}
            node.install.link.admit(sorted(others), hello_open=False)

    def offline(self, name: str) -> None:
        """Take the install off the network and stop its inbox."""
        node = self.nodes[name]
        node.stop_inbox()
        self.network.links.pop(node.install.link.node_id, None)

    def online(self, name: str) -> None:
        """Put the install back on the network and restart its inbox."""
        node = self.nodes[name]
        self.network.links[node.install.link.node_id] = node.install.link
        node.start_inbox()

    def feed(self, name: str) -> None:
        """Give `name` the log entries made since it last got any (as a local append)."""
        node = self.nodes[name]
        for record in self.log.entries[node.fed :]:
            node.engine.append_entry(self.room_id, record)
        node.fed = len(self.log.entries)

    def post(self, name: str, text: str = "hi", item_type: str = "chat", **fields: Any) -> str:
        """`name` posts an item through its room_content API; returns the item hash."""
        content = fields or {"text": text}
        return self.nodes[name].engine.content.post(self.room_id, item_type, content).hash

    def has(self, name: str, hashes: list[str]) -> dict[str, list[str]]:
        return self.nodes[name].engine.has(self.room_id, hashes)


class ClusterFactory:
    """Makes clusters under `tmp_path`; `close()` stops every inbox thread it started."""

    def __init__(self, tmp_path: Path) -> None:
        self._tmp_path = tmp_path
        self._clusters: list[Cluster] = []

    def make(
        self,
        names: str = "abc",
        mode: str = "full_trust",
        partial: tuple[str, ...] = (),
        strangers: str = "",
        prepare: Callable[[RoomLog, dict[str, Signer]], None] | None = None,
    ) -> Cluster:
        """`make("abc", mode=..., partial=("b",), strangers=("d",))`."""
        tmp_path = self._tmp_path
        network = FakeNetwork()
        installs = {n: make_install(network, tmp_path / "installs", n) for n in names + strangers}
        signers = {n: signer_of(i) for n, i in installs.items()}
        log = RoomLog(signers[names[0]], mode)
        for index, name in enumerate(names[1:], start=1):
            log.join(signers[name], [signers[n] for n in names[:index]])
        if prepare:
            prepare(log, signers)
        nodes: dict[str, Node] = {}
        for name, install in installs.items():
            pairing = FakePairing()
            engine = SyncEngine(
                install.identity, install.state_dir, lambda i=install: i.link, lambda p=pairing: p
            )
            node = Node(install, signers[name], engine, pairing)
            if name in names:
                records = log.records(1) if name in partial else log.records()
                register(install.state_dir, tmp_path / "homes" / name, log, records)
                node.fed = len(records)
                engine.rooms.reload()
            node.start_inbox()
            nodes[name] = node
        cluster = Cluster(network, log, nodes)
        self._clusters.append(cluster)
        return cluster

    def close(self) -> None:
        """Stop every node's inbox thread."""
        for cluster in self._clusters:
            for node in cluster.nodes.values():
                node.stop_inbox()
