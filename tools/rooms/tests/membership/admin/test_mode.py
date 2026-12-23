"""A mode change up waits for each member's opt-in; opt-in is judged against a fresh summary."""

import threading
from pathlib import Path

import pytest

from signal_rooms.membership.admin import AdminError, change_mode, opt_in, room_view
from signal_rooms.membership.join import JoinDeps, build_summary


def _summary(cluster, name: str):
    """`summary(room_id)` for install `name`, as the opt-in route builds it."""
    node = cluster[name]
    home = Path(node.room.folder).parent
    join = JoinDeps(node.install.identity, node.install.state_dir, home, node.engine, host=None)
    return lambda room_id: build_summary(join, room_id)


def test_mode_up_waits_for_opt_in(make_cluster, deps):
    cluster = make_cluster("abc", mode="secure")
    cluster.settle()
    change_mode(deps(cluster, "a"), cluster.room_id, "full_trust")
    cluster.settle()
    item = cluster.post("a", item_type="file_version", path="a.txt")
    cluster.settle()
    assert cluster.has("b", [item]) == {"accepted": [item], "with_fields": []}  # a stub only
    summary = _summary(cluster, "b")
    shown = summary(cluster.room_id)
    opt_in(deps(cluster, "b"), cluster.room_id, shown["hash"], True, summary)
    cluster.settle()
    assert cluster.has("b", [item])["with_fields"] == [item]


@pytest.mark.parametrize(
    ("full_trust", "stale", "trust", "words"),
    [
        (True, True, True, "changed since you looked"),
        (True, False, False, "I know these people"),
        (False, False, True, "not above the member's current mode"),  # already at the room's mode
    ],
)
def test_opt_in_refusals(make_cluster, deps, full_trust, stale, trust, words):
    cluster = make_cluster("abc", mode="secure")
    cluster.settle()
    if full_trust:
        change_mode(deps(cluster, "a"), cluster.room_id, "full_trust")
        cluster.settle()
    summary = _summary(cluster, "b")
    given = "00" * 32 if stale else summary(cluster.room_id)["hash"]
    with pytest.raises(AdminError, match=words):
        opt_in(deps(cluster, "b"), cluster.room_id, given, trust, summary)


def test_opt_in_holds_the_room_from_the_look_to_the_signature(make_cluster, deps):
    cluster = make_cluster("ab", mode="secure")
    cluster.settle()
    change_mode(deps(cluster, "a"), cluster.room_id, "full_trust")
    cluster.settle()
    summary, lock = _summary(cluster, "b"), cluster["b"].room.lock
    seen_hash, taken = summary(cluster.room_id)["hash"], []

    def look(room_id):
        other = threading.Thread(target=lambda: taken.append(lock.acquire(blocking=False)))
        other.start()
        other.join()
        return summary(room_id)

    opt_in(deps(cluster, "b"), cluster.room_id, seen_hash, True, look)
    assert taken == [False]


def test_view_names_who_has_not_opted_in(make_cluster, deps):
    cluster = make_cluster("abc", mode="secure")
    cluster.settle()
    change_mode(deps(cluster, "a"), cluster.room_id, "full_trust")
    cluster.settle()
    view = room_view(deps(cluster, "b"), cluster.room_id, {cluster["b"].signer.pub: "Bea"})
    by_name = {m["name"]: m for m in view["members"]}
    assert by_name["Bea"]["opt_in_text"] == "Bea: still Secure (hasn't opted in)"
    assert view["opt_in_needed"] and view["you"]["role"] == "member"
    assert view["you"]["can"]["mode"] is False and view["mode_name"] == "Full trust"
