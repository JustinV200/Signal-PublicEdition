"""The fetcher against fake members: moving to another holder, sharing turns, rests, bad tails."""

import pytest
from fakes.transfer_env import FakeLink, fake_engine, member, serving, sha_of

from signal_rooms.files.transfer import Progress
from signal_rooms.files.transfer import fetch as fetch_module
from signal_rooms.files.transfer.fetch import Fetcher, Want
from signal_rooms.files.transfer.parts import PartStore
from signal_rooms.sidecar import SidecarError
from signal_rooms.wire import encode_error

A, B = member("a"), member("b")
DATA = bytes(range(256)) * 1024  # 256 KiB


class Clock:
    """A monotonic clock that only moves when told to, `wait` included (it stands in for stop)."""

    def __init__(self) -> None:
        self.now = 100.0

    def monotonic(self) -> float:
        return self.now

    def wait(self, seconds: float) -> bool:
        self.now += seconds
        return False

    def is_set(self) -> bool:
        return False


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(fetch_module, "time", clock)
    return clock


class Rig:
    """A fetcher over the given members, and the parts it fills."""

    def __init__(self, env, clock, peers, behaviours) -> None:
        self.clock, self.link = clock, FakeLink(behaviours)
        self.engine = fake_engine(env, peers, self.link)
        self.fetcher = Fetcher(self.engine, Progress())
        self.parts = PartStore(env.tmp / "parts")
        self.room_id = env.room_id
        self.arrived: dict[str, int] = {}  # sha -> requests sent when it became whole

    def want(self, data: bytes) -> Want:
        return Want(self.room_id, sha_of(data), len(data), ("k",), self.parts)

    def tick(self, *wants: Want) -> None:
        def whole(want, path) -> None:
            assert sha_of(path.read_bytes()) == want.sha256
            self.arrived[want.sha256] = len(self.link.sent)

        self.fetcher.fetch(list(wants), self.clock, whole)  # the clock is the stop event too


def gone(body):
    raise SidecarError("no route")


def missing(body):
    return encode_error("this member doesn't have that file")


def test_another_holder_finishes_the_part_from_the_same_offset(env, clock):
    behaviours = {A.node: serving(DATA), B.node: missing}
    rig = Rig(env, clock, [A, B], behaviours)

    def once_then_gone(body):
        behaviours[A.node], behaviours[B.node] = gone, serving(DATA)
        return serving(DATA)(body)

    behaviours[A.node] = once_then_gone
    want = rig.want(DATA)
    for _ in range(3):
        rig.tick(want)
        clock.now += 5
    assert want.sha256 in rig.arrived
    first_of_a = rig.link.sent[0][1]["length"]
    from_b = [body["offset"] for node, body in rig.link.sent if node == B.node]
    assert min(from_b) == first_of_a  # never from the start again


def test_a_big_file_does_not_hold_up_a_small_one(env, clock):
    def slowly(body):
        clock.now += 2
        return serving(big if body["sha256"] == sha_of(big) else small)(body)

    big, small = DATA * 4, b"small"
    rig = Rig(env, clock, [A], {A.node: slowly})
    rig.tick(rig.want(big), rig.want(small))
    assert rig.arrived[sha_of(small)] <= 3


def test_a_resting_member_is_asked_as_soon_as_its_link_returns(env, clock):
    behaviours = {A.node: gone}
    rig = Rig(env, clock, [A], behaviours)
    want = rig.want(DATA)
    for _ in range(5):  # long rests by now
        rig.tick(want)
        clock.now += 40
    clock.now -= 39
    rig.engine.ticker.links = set()
    rig.tick(want)
    asked, behaviours[A.node] = len(rig.link.sent), serving(DATA)
    rig.engine.ticker.links = {A.node}
    rig.tick(want)
    assert len(rig.link.sent) > asked and want.sha256 in rig.arrived


def test_a_part_with_a_bad_tail_starts_over(env, clock):
    rig = Rig(env, clock, [A, B], {A.node: serving(DATA), B.node: serving(DATA)})
    want = rig.want(DATA)
    rig.parts.append(want.sha256, 0, DATA[: 32 << 10] + bytes(16 << 10))
    for _ in range(3):
        rig.tick(want)
    assert want.sha256 in rig.arrived
    assert 0 in [body["offset"] for _, body in rig.link.sent]
