"""A direct message over the fake network: accept, chat, a leave while offline, and who is out."""

import pytest

from signal_rooms.dm import end_dm
from signal_rooms.membership.join import JoinError, call_rpc
from signal_rooms.sidecar import SidecarError
from signal_rooms.wire import encode_request, parse_reply


def test_accept_chat_and_a_leave_while_the_other_is_offline(make_world):
    world = make_world(strangers="d")
    cluster = world.cluster
    room = world.open("a", "b")
    content = cluster["a"].engine.content
    assert not content.can_post(room, "chat")  # nothing is written before they accept
    world.open("b", "a")
    cluster.settle()
    world.post("a", room, "from a")
    world.post("b", room, "from b")
    cluster.settle()
    for name in "ab":
        assert world.texts(name, room) == {"from a", "from b"}

    cluster.open_doors()  # even a stranger the sidecar lets in gets nothing
    frame = encode_request("want_entries", room, {"hashes": [room], "have": []})
    try:
        raw = cluster["d"].install.link.send(cluster["a"].signer.node, frame, timeout_ms=5000)
    except SidecarError:
        pass
    else:
        assert not parse_reply(raw["frame"], "want_entries").ok

    for method in ("dm_card", "invite_card", "invite_pass"):
        with pytest.raises(JoinError, match="unknown method"):
            call_rpc(world.deps("b"), cluster["a"].signer.node, room, method, {})

    cluster.offline("b")
    end_dm(world.deps("a"), room, block=False)
    cluster.settle()
    cluster.online("b")
    cluster.settle(3)
    for name in "ab":
        assert [d["state"] for d in world.dms(name)] == ["ended"]
        assert world.texts(name, room) == {"from a", "from b"}  # old messages stay readable
