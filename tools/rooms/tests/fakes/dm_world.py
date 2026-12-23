"""Direct messages over a sync cluster: each install's deps, its `dm_card` handler and a clock.

Built on fakes.sync_cluster: the named installs share one ordinary room. No pytest import.
"""

import time

from fakes.sync_cluster import Cluster

from signal_rooms.dm import list_dms, open_dm, register_dm_rpc, tick_dms
from signal_rooms.membership.join import InviteKeys, JoinDeps, register_invite_rpc


class DmWorld:
    """The cluster's installs as people who can message each other."""

    def __init__(self, cluster: Cluster) -> None:
        self.cluster = cluster
        self.now = time.time()
        for name, node in cluster.nodes.items():
            register_dm_rpc(lambda n=name: self.deps(n), node.engine.register_rpc)
            register_invite_rpc(lambda n=name: self.deps(n), InviteKeys(), node.engine.register_rpc)
        cluster.settle()

    def deps(self, name: str) -> JoinDeps:
        """`name`'s deps, its rooms home under its state folder's parent."""
        node = self.cluster[name]
        state_dir = node.install.state_dir
        home = state_dir.parent.parent / "homes" / name
        return JoinDeps(
            node.install.identity, state_dir, home, node.engine, node.pairing, lambda: self.now
        )

    def key(self, name: str) -> str:
        return self.cluster[name].signer.pub

    def open(self, name: str, other: str) -> str:
        """`name` clicks "message" on `other`; returns the direct message's room id."""
        return open_dm(self.deps(name), self.key(other))["room"]

    def dms(self, name: str) -> list[dict]:
        return list_dms(self.deps(name))["dms"]

    def requests(self, name: str) -> list[dict]:
        return list_dms(self.deps(name))["requests"]

    def post(self, name: str, room: str, text: str) -> str:
        return self.cluster[name].engine.content.post(room, "chat", {"text": text}).hash

    def texts(self, name: str, room: str) -> set[str]:
        """The chat texts `name` holds in `room`."""
        content = self.cluster[name].engine.content
        return {fields["text"] for _, fields in content.accepted(room, "chat")}

    def tick(self, name: str) -> None:
        """One pass of `name`'s dm worker, then let everything sync."""
        tick_dms(self.deps(name))
        self.cluster.settle()
