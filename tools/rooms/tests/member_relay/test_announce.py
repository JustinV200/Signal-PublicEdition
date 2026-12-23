"""Announcer: our offer goes to members only, once, and is withdrawn when we switch off."""

from types import SimpleNamespace

from signal_rooms.member_relay import Announcer, Offer, OfferBook

OFFER = Offer("https://127.0.0.1:7000", b"cert")


def test_members_hear_it_once_and_then_the_withdrawal(make_cluster, tmp_path):
    cluster = make_cluster("abc", strangers="d")
    books = {}
    for name in "bc":
        books[name] = OfferBook(tmp_path / f"book-{name}", allow_loopback=True)
        cluster[name].engine.register_rpc("relay_offer", books[name].handle)
    cluster.settle()
    offers = {cluster.room_id: OFFER}
    announcer = Announcer(cluster["a"].engine, SimpleNamespace(own_offers=lambda: dict(offers)))
    link = cluster["a"].install.link
    sent = []
    real_send = link.send
    link.send = lambda node, *a, **k: sent.append(node) or real_send(node, *a, **k)
    keys = {cluster["a"].signer.pub}

    announcer.step(0.0)
    members = sorted(cluster[n].install.link.node_id for n in "bc")
    assert sent == members
    assert all(b.current(cluster.room_id, keys) for b in books.values())
    announcer.step(10.0)
    assert sent == members  # acknowledged, so not again yet

    # Kicked and reinstated, both learned in one pull: c forgot our offer, so it is told again.
    c = cluster["c"]
    cluster.log.kick(cluster["a"].signer, c.signer)
    cluster.log.add(cluster["a"].signer, "reinstate", member=c.signer.pub, endpoint=c.signer.node)
    cluster.feed("a")
    del sent[:]
    announcer.step(14.0)
    assert sent == [c.install.link.node_id]
    del sent[:]

    # A node sync knows is offline waits; it is told once it is heard from again.
    ticker = cluster["a"].engine.ticker
    b = cluster["b"].install.link.node_id
    ticker._retry_at[b] = float("inf")
    announcer.step(14.0 + 31 * 60)
    assert sent == [c.install.link.node_id]
    ticker.heard(b)
    announcer.step(14.0 + 32 * 60)
    assert sent[-1] == b
    del sent[:]

    offers.clear()
    announcer.step(14.0 + 33 * 60)
    assert sent == members
    assert not any(b.current(cluster.room_id, keys) for b in books.values())
