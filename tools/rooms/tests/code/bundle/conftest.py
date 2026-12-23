"""Fixtures for the WIP bundle tests: two member clones of one bare remote (real git)."""

from types import SimpleNamespace

import pytest
from fakes.wip_repos import make_clone, make_remote


@pytest.fixture
def clones(tmp_path) -> SimpleNamespace:
    """`clones.a` and `clones.b`, both clones of `clones.remote`'s main."""
    remote = make_remote(tmp_path)
    return SimpleNamespace(
        remote=remote, a=make_clone(tmp_path, remote, "a"), b=make_clone(tmp_path, remote, "b")
    )
