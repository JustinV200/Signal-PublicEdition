"""The ticker's backoff for a peer that stays unreachable."""


def test_a_long_dead_peer_does_not_stop_the_others_syncing(make_cluster):
    cluster = make_cluster("abc")
    cluster.settle()
    cluster.tick("a")  # poll links now: a link seen as new would reset the count below
    a = cluster["a"]
    # Jobs run in target order (random keys), so the dead peer is whichever comes first.
    names = {cluster[n].install.link.node_id: n for n in "bc"}
    dead, live = (names[peer.node] for peer in a.engine.targets(a.room))
    cluster.offline(dead)
    item = cluster.post(live, "still here")
    # Days of failed dials: 2 ** (fails - 1) no longer fits in a float.
    a.engine.ticker._fails[cluster[dead].install.link.node_id] = 5000
    cluster.tick("a")
    assert cluster.has("a", [item])["with_fields"] == [item]
