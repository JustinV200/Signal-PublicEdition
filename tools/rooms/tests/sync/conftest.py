"""Fixtures for the sync tests: `make_cluster(names)` over fakes.sync_cluster.ClusterFactory."""

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fakes.sync_cluster import Cluster, ClusterFactory


@pytest.fixture
def make_cluster(tmp_path: Path) -> Iterator[Callable[..., Cluster]]:
    """A factory: `make_cluster("abc", mode=..., partial=("b",), strangers=("d",))`."""
    factory = ClusterFactory(tmp_path)
    yield factory.make
    factory.close()
