"""Installs for the join tests: real engines and PairHosts on a fake network, no rooms yet.

Each install gets a profile named after it, a SyncEngine, a PairHost on its fake link, an inbox
thread and `JoinDeps` (rooms home under `tmp_path/homes/<name>`). One shared settable clock
dates entries and codes, so expiry needs no sleeping. `tick` jumps a node's ticker 100 s (a full
sync cycle) and `settle` ticks every online node a few times, which is all the "network" there
is. No pytest import (U13b-3 and the proof scripts reuse the helpers).
"""

import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from fakes.fake_link import FakeNetwork, Install, make_install

from signal_rooms.membership.join import JoinDeps
from signal_rooms.pairing import PairHost
from signal_rooms.sync import InboxLoop, SyncEngine

CYCLE_JUMP = 100.0


class Clock:
    """A settable wall clock shared by every install (starts at the real time)."""

    def __init__(self) -> None:
        self.now = time.time()

    def __call__(self) -> float:
        return self.now


@dataclass
class JoinNode:
    """One install: identity, engine, pairing host, deps and its inbox thread."""

    install: Install
    engine: SyncEngine
    host: PairHost
    deps: JoinDeps
    ticks: float = 0.0
    _stop: threading.Event = field(default_factory=threading.Event)
    _thread: threading.Thread | None = None

    @property
    def key(self) -> str:
        """This install's identity key (64 hex)."""
        return self.install.identity.identity_public_key

    @property
    def node(self) -> str:
        """This install's node id."""
        return self.install.link.node_id

    def start_inbox(self) -> None:
        self._stop = threading.Event()
        loop = InboxLoop(lambda: self.install.link, self.engine, lambda: self.host, 50)
        self._thread = threading.Thread(target=loop.run, args=(self._stop,), daemon=True)
        self._thread.start()

    def stop_inbox(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(5)


class JoinCluster:
    """Named installs on one fake network."""

    def __init__(self, tmp_path: Path, names: str) -> None:
        self.network = FakeNetwork()
        self.clock = Clock()
        self.nodes: dict[str, JoinNode] = {}
        for name in names:
            install = make_install(self.network, tmp_path / "installs", name)
            host = PairHost(lambda i=install: i.link, self.clock)
            engine = SyncEngine(
                install.identity, install.state_dir, lambda i=install: i.link, lambda h=host: h
            )
            home = tmp_path / "homes" / name
            deps = JoinDeps(install.identity, install.state_dir, home, engine, host, self.clock)
            node = JoinNode(install, engine, host, deps)
            node.start_inbox()
            self.nodes[name] = node

    def __getitem__(self, name: str) -> JoinNode:
        return self.nodes[name]

    def tick(self, name: str, jump: float = CYCLE_JUMP) -> None:
        """Step `name`'s ticker `jump` seconds on (a big jump starts a cycle of pulls)."""
        node = self.nodes[name]
        node.ticks += jump
        node.engine.ticker.step(node.ticks)

    def settle(self, rounds: int = 3) -> None:
        """Full cycles on every online node, so logs, admission and notifies are in step."""
        for _ in range(rounds):
            for name, node in self.nodes.items():
                if node.install.link.node_id in self.network.links:
                    self.tick(name)

    def offline(self, name: str) -> None:
        """Take the install off the network and stop its inbox, like a powered-off PC."""
        node = self.nodes[name]
        node.stop_inbox()
        self.network.links.pop(node.install.link.node_id, None)

    def close(self) -> None:
        """Stop every inbox thread."""
        for node in self.nodes.values():
            node.stop_inbox()
