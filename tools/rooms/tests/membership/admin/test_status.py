"""The index status the log gives us: removed once the log holds our entries but no admission."""

from signal_rooms.membership.admin import target_status


def test_unplaced_join_is_removed_and_unknown_key_is_left_alone(make_cluster):
    cluster = make_cluster("ab", strangers="d")
    d = cluster["d"].signer
    # d's join request, never approved
    cluster.log.add(d, "join_request", **cluster.log.request_fields(d))
    cluster.feed("a")
    room = cluster["a"].room
    room.own_key = d.pub
    assert target_status(room, d.node) == "removed"
    room.own_key = "ab" * 32  # a key the log never heard of: no verdict yet
    assert target_status(room, d.node) is None
