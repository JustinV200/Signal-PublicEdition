"""The /report routes: only the console may tick, and a tick changes only what it names."""

from types import SimpleNamespace

import pytest
from fakes.join_cluster import JoinCluster
from fakes.join_steps import new_room, pair

from signal_rooms.daemon.api.route_types import ANY_CALLER, CONSOLE_ONLY
from signal_rooms.daemon.api.routes import report as routes
from signal_rooms.daemon.service import ServiceError
from signal_rooms.membership.report import ReportService

BY_PATH = {route.path: route for route in routes.ROUTES}


@pytest.fixture
def cluster(tmp_path):
    made = JoinCluster(tmp_path, "ab")
    yield made
    made.close()


def test_who_may_call():
    assert BY_PATH["/report/opt-in"].callers == CONSOLE_ONLY
    assert BY_PATH["/report/mine"].callers == BY_PATH["/report/list"].callers == ANY_CALLER


def test_opt_in_changes_only_given_keys(cluster, tmp_path):
    room, code = new_room(cluster)
    pair(cluster, "b", code)  # B's room is still pending: ticks come before the join
    node = cluster["b"]
    service = ReportService(lambda: node.deps, node.install.state_dir, lambda _: pytest.fail())
    context = SimpleNamespace(component={"report": service}.__getitem__)
    save = BY_PATH["/report/opt-in"].handler
    picked = tmp_path / "budget.xlsx"
    picked.write_bytes(b"123")
    save(context, {"room": room, "information": "I know SQL\r\nand C", "files": [str(picked)]})
    saved = save(context, {"room": room, "ticked": ["files"]})
    assert saved == {
        "ticked": ["files"],
        "files": [{"name": "budget.xlsx", "size": 3}],
        "information": "I know SQL\nand C",
        "scripts": [],
    }
    with pytest.raises(ServiceError, match="No such room"):
        save(context, {"room": "cd" * 32, "ticked": []})
    with pytest.raises(ServiceError, match="isn't a file"):
        save(context, {"room": room, "files": [str(tmp_path)]})


@pytest.mark.parametrize("path", ["/report/mine", "/report/list"])
def test_a_room_that_is_not_open_is_refused(cluster, monkeypatch, path):
    room, _ = new_room(cluster)
    node = cluster["a"]
    service = ReportService(lambda: node.deps, node.install.state_dir, lambda _: pytest.fail())
    context = SimpleNamespace(component={"report": service}.__getitem__)
    monkeypatch.setattr(node.deps.engine.rooms, "get", lambda _: None)  # its log isn't loaded
    with pytest.raises(ServiceError, match="isn't ready yet"):
        BY_PATH[path].handler(context, {"room": room})
