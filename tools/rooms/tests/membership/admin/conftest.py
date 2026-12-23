"""Fixtures for the admin tests: `make_cluster` and `deps(cluster, name)`."""

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fakes.sync_cluster import Cluster, ClusterFactory

from signal_rooms.membership.admin import AdminDeps


@pytest.fixture
def make_cluster(tmp_path: Path) -> Iterator[Callable[..., Cluster]]:
    """A factory: `make_cluster("abc", mode=...)` (see fakes.sync_cluster)."""
    factory = ClusterFactory(tmp_path)
    yield factory.make
    factory.close()


@pytest.fixture
def deps() -> Callable[[Cluster, str], AdminDeps]:
    """`deps(cluster, name)`: the admin deps of install `name` (identity, state, home, engine)."""

    def build(cluster: Cluster, name: str) -> AdminDeps:
        node = cluster[name]
        home = Path(node.room.folder).parent
        return AdminDeps(node.install.identity, node.install.state_dir, home, node.engine)

    return build
