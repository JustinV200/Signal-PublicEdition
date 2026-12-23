"""Fixtures for the WIP transfer tests: a cluster of installs, one clone and one WipService each."""

from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest
from fakes.sync_cluster import ClusterFactory
from fakes.wip_repos import make_clone, make_remote

from signal_rooms.choices import agreed
from signal_rooms.code.bundle import WipService, register_handlers
from signal_rooms.code.repos import LinkTarget, link_repo


@pytest.fixture
def world(tmp_path: Path) -> Iterator[Callable[..., SimpleNamespace]]:
    """`world("ab", mode=...)`: the cluster plus a linked clone, service and fingerprint each."""
    factories: list[ClusterFactory] = []

    def build(names: str = "ab", mode: str = "full_trust") -> SimpleNamespace:
        folder = tmp_path / f"world{len(factories)}"  # a test may build more than one world
        factories.append(ClusterFactory(folder))
        cluster = factories[-1].make(names, mode=mode)
        cluster.settle()
        remote = make_remote(folder)
        clones, services, repos = {}, {}, {}
        for name in names:
            node = cluster[name]
            clones[name] = make_clone(folder, remote, f"clone-{name}")
            with agreed(node.engine, cluster.room_id) as agreement:
                target = LinkTarget(node.install.state_dir, cluster.room_id, agreement)
                repos[name] = link_repo(target, clones[name].path)
            key = node.install.identity.identity_public_key
            services[name] = WipService(node.engine, node.install.state_dir, key)
            register_handlers(node.engine, services[name])
        fps = {name: service.own_fp for name, service in services.items()}
        return SimpleNamespace(
            cluster=cluster, clone=clones, svc=services, repo=repos, fp=fps, remote=remote
        )

    yield build
    for factory in factories:
        factory.close()
