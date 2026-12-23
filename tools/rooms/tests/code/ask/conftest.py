"""Fixtures for the ask tests: members on a fake network, B with a linked clone and a service.

Sessions is faked; the temp folder is moved under the test's own folder.
"""

import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest
from fakes.sync_cluster import ClusterFactory
from fakes.wip_repos import make_clone, make_remote

from signal_rooms.choices import agreed
from signal_rooms.code.ask import AskService, register_ask_rpc
from signal_rooms.code.repos import LinkTarget, link_repo, set_rules


class FakeSessions:
    """Records each start and the files the agent would see; answers `state`."""

    def __init__(self) -> None:
        self.starts: list[dict] = []
        self.seen: list[list[str]] = []
        self.state = "done"
        self.text = "the answer"
        self.start_error: Exception | None = None

    def start_request(self, args: dict) -> tuple[str, str]:
        self.starts.append(args)
        folder = Path(args["folder"])
        names = (p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())
        self.seen.append(sorted(names))
        if self.start_error:
            raise self.start_error
        return "agent", "turn"

    def request_result(self, room: str, agent_id: str, turn_id: str) -> dict:
        return {"state": self.state, "text": self.text, "error": None}


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable]:
    """`world(mode)`: a room of a, b and c; b shares a clone and answers asks."""
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    factories: list[ClusterFactory] = []

    def build(mode: str = "secure") -> SimpleNamespace:
        factories.append(ClusterFactory(tmp_path / "cluster"))
        cluster = factories[-1].make("abc", mode=mode)
        cluster.settle()
        b = cluster["b"]
        clone = make_clone(tmp_path, make_remote(tmp_path), "clone-b")

        def target(links_of: str) -> LinkTarget:
            # Under what b agreed to in its room, also for a room id it isn't in.
            with agreed(b.engine, cluster.room_id) as agreement:
                return LinkTarget(b.install.state_dir, links_of, agreement)

        repo = link_repo(target(cluster.room_id), clone.path)
        sessions = FakeSessions()
        service = AskService(b.engine, b.install.state_dir, sessions)
        service.deps.poll_s = 0
        register_ask_rpc(b.engine, service)
        return SimpleNamespace(
            cluster=cluster,
            room=cluster.room_id,
            key={name: cluster[name].signer.pub for name in "abc"},
            state_dir=b.install.state_dir,
            clone=clone,
            repo=repo,
            link=lambda links_of, path: link_repo(target(links_of), path),
            rules=lambda repo_id, changes: set_rules(target(cluster.room_id), repo_id, changes),
            service=service,
            sessions=sessions,
            temp=temp,
        )

    yield build
    for factory in factories:
        factory.close()
