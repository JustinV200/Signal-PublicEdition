"""The join pass: a join must carry a pass signed by its own code's key, over its own claim."""

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fakes.join_pass import PASS_PUB, pass_sig
from fakes.rules_script import NODE, B
from fakes.sync_room import RoomLog, new_signer

from signal_rooms.log import LOG_KIND
from signal_rooms.log.order import replay
from signal_rooms.log.recovery import ROOM_RULES
from signal_rooms.log.rules import check_join_pass
from signal_rooms.signing import verify_record

ROOM, REF, TS = "11" * 32, "22" * 32, 500
JOINER = "33" * 32


def _body(**changes):
    """A join_request body whose pass is good for (ROOM, REF, JOINER, NODE, TS), then changed."""
    body = {"op": "join_request", "room": ROOM, "via": REF, "endpoint": NODE, "ts": TS}
    body["pass_sig"] = pass_sig(ROOM, REF, JOINER, NODE, TS)
    return body | changes


OTHER_SIG = pass_sig(ROOM, "44" * 32, JOINER, NODE, TS)
ROWS = [
    ("good pass", PASS_PUB, JOINER, {}, True),
    ("pass by another key", Ed25519PrivateKey.generate().public_key().public_bytes_raw().hex(),
     JOINER, {}, False),
    ("another room", PASS_PUB, JOINER, {"room": "55" * 32}, False),
    ("another code", PASS_PUB, JOINER, {"via": "44" * 32}, False),
    ("another joiner", PASS_PUB, B, {}, False),
    ("another endpoint", PASS_PUB, JOINER, {"endpoint": "66" * 32}, False),
    ("another ts", PASS_PUB, JOINER, {"ts": TS + 1}, False),
    ("another code's pass", PASS_PUB, JOINER, {"pass_sig": OTHER_SIG}, False),
    ("pass key isn't a key", "zz", JOINER, {}, False),
    ("pass key not a curve point", "ff" * 32, JOINER, {}, False),
]  # fmt: skip


@pytest.mark.parametrize(
    ("pass_key", "joiner", "changes", "good"),
    [row[1:] for row in ROWS],
    ids=[row[0] for row in ROWS],
)
def test_join_pass_table(pass_key, joiner, changes, good):
    problem = check_join_pass(pass_key, joiner, _body(**changes))
    assert (problem is None) is good


def test_replay_drops_join_with_another_codes_pass():
    # Two live codes; a join citing code 2 with the pass made for the standing code is dropped on
    # replay, and the honest join before it is placed.
    owner, good, bad = new_signer(1), new_signer(2), new_signer(3)
    log = RoomLog(owner)
    log.join(good, [owner])
    code2 = log.add(owner, "code_create", code="aa" * 32, expires=log.now + 3000, pass_key=PASS_PUB)
    bad_request = log.add(bad, "join_request", **{**log.request_fields(bad), "via": code2})
    result = replay([verify_record(r, kind=LOG_KIND) for r in log.records()], ROOM_RULES)
    assert set(result.dropped) == {bad_request}
    assert good.pub in result.state.members
