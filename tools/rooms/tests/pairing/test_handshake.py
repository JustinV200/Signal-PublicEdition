"""The pairing handshake over the fake network: right and wrong codes, limits, replays."""

import hmac
from collections.abc import Callable

import pytest
from spake2 import SPAKE2_A

from signal_rooms.log.rules import check_join_pass
from signal_rooms.pairing import Joiner, JoinOptions, PairingError, join_with_code
from signal_rooms.pairing.frames import encode_ok, encode_pake1, encode_pake2, parse_reply
from signal_rooms.pairing.keys import (
    ID_INVITER,
    ID_JOINER,
    session_keys,
    spake_password,
)
from signal_rooms.pairing.payload import open_offer

# Short dials, so a code nobody serves fails fast.
QUICK = JoinOptions(timeout_s=0.3, retry_s=0.05)


def joiner_of(install) -> Joiner:
    return Joiner(install.link.node_id, install.identity.identity_public_key)


def join(world, text: str | None = None, who: str = "b"):
    install = getattr(world, who)
    return join_with_code(install.link, joiner_of(install), text or world.code.text, QUICK)


def reason_of(world, text: str | None = None) -> PairingError:
    with pytest.raises(PairingError) as error:
        join(world, text)
    return error.value


def test_right_code_pairs_and_is_multi_use(world) -> None:
    for who in ("b", "c", "b"):
        paired = join(world, who=who)
        assert paired.offer == world.offer
        # The pass is the host's, for this joiner and its node, dated by the host's clock.
        install = getattr(world, who)
        claim = {
            "op": "join_request", "room": world.offer.room, "via": world.offer.code_entry,
            "endpoint": install.link.node_id, "ts": int(world.clock.now),
            "pass_sig": paired.join_pass.sig,
        }  # fmt: skip
        assert paired.join_pass.ts == claim["ts"]
        assert (
            check_join_pass(world.pass_public(), install.identity.identity_public_key, claim)
            is None
        )
    offer = paired.offer
    assert offer.room == world.record.hash
    assert world.host.codes()[0]["failed"] == 0
    assert world.host.paired() == {
        world.b.link.node_id: offer.room,
        world.c.link.node_id: offer.room,
    }


def test_wrong_secret_costs_one_guess(world) -> None:
    assert reason_of(world, world.wrong_text()).reason == "wrong_code"
    # The joiner stops there, so the host sees the guess end when the session times out.
    world.pass_session_ttl()
    assert world.host.codes()[0]["failed"] == 1
    assert join(world).offer == world.offer


def test_three_failures_close_the_code(world) -> None:
    for _ in range(3):
        assert reason_of(world, world.wrong_text()).reason == "wrong_code"
    # Three unconfirmed sessions are live: a fourth start would be a fourth guess, so it waits.
    busy = reason_of(world)
    assert (busy.reason, busy.words) == ("refused", "busy, try again")
    world.pass_session_ttl()
    assert world.host.codes()[0]["closed_reason"] is not None
    assert world.network.rendezvous == {}
    assert reason_of(world).reason == "unreachable"


@pytest.mark.parametrize("how", ["expire", "revoke"])
def test_expired_or_revoked_refused(world, how: str) -> None:
    if how == "expire":
        world.clock.now += 901
        assert world.host.sweep() == [world.code.public]
    else:
        assert world.host.close_code(world.code.public)
    assert reason_of(world).reason == "unreachable"
    assert world.host.close_code(world.code.public) is False


def test_expired_code_stays_closed_when_the_clock_steps_back(world) -> None:
    world.clock.now += 901
    world.host.sweep()
    world.clock.now -= 10_000
    assert reason_of(world).reason == "unreachable"


def _first_flight(world, sid: str) -> tuple[SPAKE2_A, bytes, dict]:
    spake = SPAKE2_A(spake_password(world.code), idA=ID_JOINER, idB=ID_INVITER)
    frame = encode_pake1(sid, spake.start())
    return (
        spake,
        frame,
        {"frame": frame, "rendezvous": world.node_id, "node_id": world.b.link.node_id},
    )


def test_duplicate_frames_are_idempotent(world) -> None:
    host, b_node = world.host, world.b.link.node_id
    sid = "11" * 16
    spake, _, item = _first_flight(world, sid)
    first = host.handle(item)
    # Replays (the sidecar may deliver twice) return the cached reply and cost nothing: three
    # more sessions still fit under the 3-guess cap.
    assert [host.handle(item) for _ in range(4)] == [first] * 4
    for other in ("22" * 16, "33" * 16):
        assert parse_reply(host.handle(_first_flight(world, other)[2]), "pake1")
    reply = parse_reply(first, "pake1")
    keys = session_keys(spake.finish(reply["msg"]), world.node_id, b_node, sid)
    assert hmac.compare_digest(reply["confirm"], keys.confirm_inviter)
    joiner = world.b.identity.identity_public_key
    confirm = {**item, "frame": encode_pake2(sid, keys.confirm_joiner, joiner)}
    sealed = host.handle(confirm)
    assert host.handle(confirm) == sealed
    fields = parse_reply(sealed, "pake2")
    paired = open_offer(fields["nonce"], fields["sealed"], keys.seal)
    assert paired.offer == world.offer
    assert host.codes()[0]["failed"] == 0


@pytest.mark.parametrize(
    "mutate",
    [
        lambda frame: frame[:-3],
        lambda frame: frame.replace(b'"pake1"', b'"pake9"'),
        lambda frame: b"\xff\xfe",
        lambda frame: b" " * 40_000,
        # a pake2 without the joiner key the pass is for
        lambda frame: encode_pake2("44" * 16, bytes(32), "ab" * 32).replace(
            b',"joiner":"' + b"ab" * 32 + b'"', b""
        ),
    ],
)
def test_bad_frames_get_an_error_reply_not_an_exception(
    world, mutate: Callable[[bytes], bytes]
) -> None:
    _, frame, item = _first_flight(world, "44" * 16)
    reply = world.host.handle({**item, "frame": mutate(frame)})
    with pytest.raises(PairingError) as error:
        parse_reply(reply, "pake1")
    assert error.value.reason == "refused"
    # A frame for a rendezvous that isn't open is refused the same way.
    unknown = world.host.handle({**item, "rendezvous": "ab" * 32})
    assert b'"ok":false' in unknown


def test_off_curve_messages_are_refused_without_a_traceback(world, caplog) -> None:
    off_curve = b"A" + b"\xff" * 32
    item = {
        "frame": encode_pake1("55" * 16, off_curve),
        "rendezvous": world.node_id,
        "node_id": world.b.link.node_id,
    }
    with pytest.raises(PairingError) as host_side:
        parse_reply(world.host.handle(item), "pake1")
    assert host_side.value.reason == "refused"
    assert caplog.records == []

    # And a host that answers the joiner with an off-curve point.
    bad = encode_ok({"msg": b"B" + b"\xff" * 32, "confirm": bytes(32)})
    link = type("Link", (), {"rendezvous_dial": lambda self, node, frame: {"frame": bad}})()
    with pytest.raises(PairingError) as joiner_side:
        join_with_code(link, Joiner("cd" * 32, "ab" * 32), world.code.text, QUICK)
    assert joiner_side.value.reason == "refused"
