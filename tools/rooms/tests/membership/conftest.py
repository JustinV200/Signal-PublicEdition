"""Fixtures for the membership tests: `make_cluster` over fakes.sync_cluster."""

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fakes.sync_cluster import Cluster, ClusterFactory


@pytest.fixture
def make_cluster(tmp_path: Path) -> Iterator[Callable[..., Cluster]]:
    """A factory: `make_cluster("abc", mode=...)` (see fakes.sync_cluster)."""
    factory = ClusterFactory(tmp_path)
    yield factory.make
    factory.close()
