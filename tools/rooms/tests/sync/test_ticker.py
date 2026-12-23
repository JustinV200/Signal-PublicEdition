"""The ticker: member-only cycles, backoff after failed or slow pulls, prompted pulls, deadlines."""

from signal_rooms.sync.protocol import PullReport
from signal_rooms.sync.protocol.pull import TOO_SLOW, UNREACHABLE


def test_cycle_backoff_and_prompted_pulls(make_cluster, monkeypatch):
    def pending_d(log, signers):
        d = signers["d"]
        log.add(d, "join_request", **log.request_fields(d))

    cluster = make_cluster("abc", strangers="de", prepare=pending_d)
    a, room_id = cluster["a"], cluster.room_id
    ticker = a.engine.ticker
    b, c, d, e = (cluster[n].install.link.node_id for n in "bcde")
    errors: dict[str, str] = {}  # node -> how its pull fails
    pulled: list[str] = []

    def fake_pull(room, peer):
        pulled.append(peer.node)
        error = errors.get(peer.node)
        return PullReport(error is None, 0, 0, 0, error)

    a.engine.puller.pull = fake_pull

    def run(jump: float = 1.0) -> set[str]:
        pulled.clear()
        cluster.tick("a", jump)
        return set(pulled)

    errors[c] = UNREACHABLE
    assert run(100) == {b, c}  # the 30 s cycle pulls members only, not pending D
    ticker.queue_pulls()
    assert run() == {b}  # C's dial failed: skipped until its retry time
    ticker.heard(c)  # C reached us
    ticker.queue_pulls()
    assert run() == {b, c}

    errors[c] = TOO_SLOW
    ticker.heard(c)
    ticker.on_behind(room_id, c)
    assert run() == {c}  # this pull ran out its time
    ticker.on_behind(room_id, c)  # C's own notify doesn't lift a slow backoff
    assert run() == set()
    a.install.link.sent_to.add(c)  # C's link comes up again
    ticker.links.discard(c)
    assert run(5) == {c}

    a.pairing.paired_nodes[e] = room_id
    for expected in ({d, e}, set()):  # a pending and a paired node: one prompted pull per cycle
        ticker.on_behind(room_id, d)
        ticker.on_behind(room_id, e)
        assert run() == expected

    monkeypatch.setattr("signal_rooms.sync.ticker.NON_MEMBER_PULL_S", -1.0)
    ticker.on_behind(room_id, d)
    assert d in run(31) and ticker.is_offline(d)  # an ok pull over the limit is still slow
    a.install.link.sent_to.add(d)  # D's link comes up: a non-member stays backed off
    ticker.links.discard(d)
    assert d not in run(5) and ticker.is_offline(d)

    notified: list[str] = []
    real_send = a.install.link.send
    a.install.link.send = lambda node, *args, **kw: (
        notified.append(node) or real_send(node, *args, **kw)
    )
    cluster.post("a")
    run()
    assert d not in notified and b in notified  # an item's notify goes to members only


def test_pull_deadline_caps_each_send(make_cluster, monkeypatch):
    cluster = make_cluster("ab", partial=("b",))
    cluster.open_doors()
    link = cluster["b"].install.link
    timeouts: list[int] = []
    real_send = link.send
    link.send = lambda node, frame, **kw: (
        timeouts.append(kw["timeout_ms"]) or real_send(node, frame, **kw)
    )
    monkeypatch.setattr("signal_rooms.sync.protocol.pull.PULL_DEADLINE_S", 2.0)
    report = cluster["b"].engine.pull(cluster.room_id, cluster["a"].install.link.node_id)
    assert report.ok and timeouts and max(timeouts) <= 2000
