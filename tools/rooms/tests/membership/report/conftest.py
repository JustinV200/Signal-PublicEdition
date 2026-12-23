"""Fixtures for the report tests: `join_cluster("ab")` installs, canned collected facts and the
`steps` the service tests share (a fixture: importlib mode can't import a sibling module)."""

import copy
from collections.abc import Callable, Iterator
from types import SimpleNamespace

import pytest
from fakes.join_cluster import JoinCluster
from fakes.join_steps import approve, confirm, pair

from signal_rooms.membership.join import advance
from signal_rooms.membership.report import METHOD, ReportService


def inline(job) -> None:
    """Collect in the calling thread, so one tick is enough."""
    job()


def _services(cluster, facts):
    """One service per install, its rpc registered, and the payloads each link sent."""
    services, sent = {}, {}
    for name, node in cluster.nodes.items():
        mine = copy.deepcopy(facts)
        service = ReportService(
            lambda n=node: n.deps,
            node.install.state_dir,
            lambda _, f=mine: copy.deepcopy(f),
            inline,
        )
        node.engine.register_rpc(METHOD, service.handle)
        services[name] = service
        frames = sent[name] = []
        real = node.install.link.send

        def spy(to, frame, *a, _real=real, _frames=frames, **k):
            _frames.append(frame)
            return _real(to, frame, *a, **k)

        node.install.link.send = spy
    return services, sent


def _reports_sent(frames) -> int:
    return sum(METHOD.encode() in frame for frame in frames)


def _join(cluster, room, code, name, voters):
    pair(cluster, name, code)
    confirm(cluster, name, room)
    for voter in voters:
        approve(cluster, voter, room, cluster[name])
    cluster.settle()
    advance(cluster[name].deps, room)
    cluster.settle()


def _from(service, cluster, room, name) -> dict | None:
    rows = service.list_reports(room)
    return next((r["report"] for r in rows if r["key"] == cluster[name].key), None)


@pytest.fixture
def join_cluster(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[Callable[[str], JoinCluster]]:
    """A factory: `join_cluster("abc")` gives installs a, b and c with no rooms."""
    made: list[JoinCluster] = []
    # A short folder: a report file sits under two 64-hex names, and tmp_path (which holds the
    # test's name) would take it past Windows' 260-character path limit.
    short = tmp_path_factory.mktemp("r")

    def make(names: str) -> JoinCluster:
        made.append(JoinCluster(short, names))
        return made[-1]

    yield make
    for cluster in made:
        cluster.close()


@pytest.fixture
def facts() -> dict:
    """What a collection returns: one tool, a computer with no GPU, a Claude plan."""
    return {
        "tools": [{"id": "mail", "name": "Mail"}],
        "computer": {
            "os": "Windows 11",
            "cpu": "Test CPU",
            "cores": 8,
            "ram_gb": 32,
            "gpus": [],
            "disk_gb": 900,
            "disk_free_gb": 500,
        },
        "claude": {"plan": "max_20x", "five_hour_left_pct": 80, "weekly_left_pct": 65},
        "skills": ["council"],
        "mcp_servers": ["mail"],
    }


@pytest.fixture
def steps() -> SimpleNamespace:
    """`services_for`, `join`, `report_from`, `reports_sent` and the `inline` collect runner."""
    return SimpleNamespace(
        inline=inline,
        services_for=_services,
        join=_join,
        report_from=_from,
        reports_sent=_reports_sent,
    )
