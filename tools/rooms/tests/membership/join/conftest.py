"""Fixtures for the join tests: `join_cluster("abc")` (the steps are in fakes/join_steps.py)."""

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fakes.join_cluster import JoinCluster


@pytest.fixture
def join_cluster(tmp_path: Path) -> Iterator[Callable[[str], JoinCluster]]:
    """A factory: `join_cluster("abc")` gives installs a, b and c with no rooms."""
    made: list[JoinCluster] = []

    def make(names: str) -> JoinCluster:
        made.append(JoinCluster(tmp_path, names))
        return made[-1]

    yield make
    for cluster in made:
        cluster.close()
