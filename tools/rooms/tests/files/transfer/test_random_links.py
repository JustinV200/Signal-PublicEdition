"""Honest members over bad links: once the links are back, our folder holds the room's files.

Real FileSync, disk steps and runner on a fake clock. The room's log is a list, other members are
made up, and every run is one seed: edits (some at the same time as another edit or a delete),
deletes and renames, slow and lossy links, members going away, and one restart of our side that
damages the parts.
"""

import base64
import hashlib
import random
from types import SimpleNamespace

import pytest

from signal_rooms.files import (
    FILE_VERSION,
    FileSync,
    SyncState,
    build_manifest,
    path_key,
    scan_folder,
    tombstone_fields,
    version_fields,
)
from signal_rooms.files.manifest import accepted_versions
from signal_rooms.files.transfer import TransferRunner, disk
from signal_rooms.files.transfer import fetch as fetch_module
from signal_rooms.files.transfer import runner as runner_module
from signal_rooms.sidecar import SidecarError
from signal_rooms.sync import Peer, PeerKind
from signal_rooms.wire import encode_error, encode_reply, loads_strict

SEEDS = range(40)  # about a minute of CPU; 200 seeds were run once by hand
ROOM = "ab" * 32
US = "ee" * 32
NAMES = [f"{n}.bin" for n in "abcdefgh"] + ["docs/one.bin", "docs/two.bin"]
ACTIVE_S = 200  # changes and trouble happen this long
SETTLE_LIMIT_S = 7200


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Clock:
    """Stands in for `time` in the fetcher and runner, and for their stop event."""

    now = 0.0

    def monotonic(self) -> float:
        return self.now

    def wait(self, seconds: float) -> bool:
        self.now += seconds
        return False

    def is_set(self) -> bool:
        return False


class Room:
    """The room's accepted file versions, as `room_content`."""

    def __init__(self) -> None:
        self.items: list = []

    def can_post(self, *args) -> bool:
        return True

    def post(self, room_id, item_type, fields, author=US):
        number = len(self.items)
        body = {"type": FILE_VERSION, "ts": 1000 + number}
        record = SimpleNamespace(hash=sha(str(number).encode()), author=author, body=body)
        self.items.append((record, dict(fields)))
        return record

    def accepted(self, *args) -> list:
        return list(self.items)

    def manifest(self) -> dict:
        return build_manifest(accepted_versions(self.items))


class Member:
    def __init__(self, number: int, rng: random.Random) -> None:
        self.peer = Peer(f"{number + 1:064x}", f"{number + 100:064x}", PeerKind.MEMBER)
        self.rate = 10_000 * 1000 ** rng.random()  # 10 KB/s to 10 MB/s
        self.rtt = rng.uniform(0.02, 0.3)
        self.loss = rng.uniform(0, 0.2)
        self.away = [(t := rng.uniform(0, ACTIVE_S), t + rng.uniform(5, 90)) for _ in range(2)]
        self.holds: dict[str, bytes] = {}

    def online(self, now: float) -> bool:
        return not any(start <= now < end for start, end in self.away)


class World:
    def __init__(self, seed: int, root, clock: Clock) -> None:
        self.rng, self.clock, self.room = random.Random(seed), clock, Room()
        self.members = [Member(n, self.rng) for n in range(self.rng.randint(2, 4))]
        self.folder, self.state_dir = root / "f", root / "s"
        self.folder.mkdir()
        self.events: list = []
        nodes = {m.peer.node: m for m in self.members}
        self.by_node = nodes
        ticker = SimpleNamespace(links=set(), is_offline=lambda n: not nodes[n].online(self.now))
        room = SimpleNamespace(room_id=ROOM, mode_of=lambda key: "full_trust")
        self.engine = SimpleNamespace(
            rooms=SimpleNamespace(get=lambda _: room, all=lambda dms=False: [room]),
            targets=lambda _: [m.peer for m in self.members],
            ticker=ticker,
            content=self.room,
            link=lambda: self,
        )
        self.boot()

    @property
    def now(self) -> float:
        return self.clock.now

    def boot(self) -> None:
        state = SyncState(self.state_dir / "files.json")
        monotonic = self.clock.monotonic
        self.sync = FileSync(ROOM, self.folder, state, admission=lambda: "us", monotonic=monotonic)
        self.runner = TransferRunner(self.state_dir, lambda _: self.sync, self.engine)

    def restart(self) -> None:
        """Our process dies; the last bytes of a part may not have reached the disk."""
        for part in self.state_dir.glob("rooms/*/transfer/*.part"):
            data = part.read_bytes()
            part.write_bytes(data[: len(data) // 2] + bytes(len(data) - len(data) // 2))
        self.boot()

    def send(self, node: str, frame: bytes, timeout_ms: int) -> dict:
        member, limit = self.by_node[node], timeout_ms / 1000
        body = loads_strict(frame)["b"]
        data = member.holds.get(body["sha256"])
        length = 0 if data is None else body["length"]
        cost = member.rtt + length / member.rate
        lost = self.rng.random() < member.loss
        if not member.online(self.now) or lost or cost > limit:
            self.clock.now += limit
            raise SidecarError("timed out")
        self.clock.now += cost
        if data is None:
            return {"frame": encode_error("this member doesn't have that file")}
        offset = body["offset"]
        chunk = data[offset : offset + length]
        reply = {"sha256": body["sha256"], "offset": offset}
        reply["data"] = base64.b64encode(chunk).decode()
        return {"frame": encode_reply("chunk", reply)}

    def change(self) -> None:
        """A member adds, edits, deletes or renames a file."""
        author = self.rng.choice(self.members)
        live = {e.current.path: e.current for e in self.room.manifest().values() if not e.deleted}
        kind = self.rng.random()
        if live and kind < 0.15:
            self.say(author, self.rng.choice(sorted(live)), None)
        elif live and kind < 0.35:
            self.rename(live)
        elif live and kind < 0.5:
            self.at_once(live)
        else:
            path = self.rng.choice(NAMES + sorted(live))  # conflict copies are edited too
            path = next((p for p in live if path_key(p) == path_key(path)), path)
            self.say(author, path, self.some_bytes())

    def some_bytes(self) -> bytes:
        return self.rng.randbytes(int(500_000 * self.rng.random() ** 3))

    def at_once(self, live: dict) -> None:
        """Two members change one file, neither having seen the other: edit, or edit and delete."""
        path = self.rng.choice(sorted(live))
        first, second = self.rng.sample(self.members, 2)
        base = self.base_of(path)
        other = None if self.rng.random() < 0.4 else self.some_bytes()
        self.say(first, path, self.some_bytes(), base)
        self.say(second, path, other, base)

    def base_of(self, path: str) -> list[str]:
        """What a member's scanner replaces: the current version and others with its content."""
        entry = self.room.manifest().get(path_key(path))
        if entry is None:
            return []
        now = entry.current
        same = [v.item for v in entry.heads if (v.sha256, v.size) == (now.sha256, now.size)]
        return [now.item, *(item for item in same if item != now.item)][:8]

    def rename(self, live: dict) -> None:
        old = self.rng.choice(sorted(live))
        version = live[old]
        holders = [m for m in self.members if version.sha256 in m.holds]
        author = self.rng.choice(holders)
        data = author.holds[version.sha256]
        if self.rng.random() < 0.3:  # case only; folders keep the spelling they have on disk
            folder, slash, name = old.rpartition("/")
            new = folder + slash + name.swapcase()
        else:
            new = self.rng.choice(NAMES)
        if path_key(new) != path_key(old):
            if any(path_key(p) == path_key(new) for p in live):
                return
            self.say(author, old, None)
        self.say(author, new, data)

    def say(self, author: Member, path: str, data: bytes | None, base: list | None = None) -> None:
        base = self.base_of(path) if base is None else base
        if data is None:
            fields = tombstone_fields(path, base)
        else:
            digest = sha(data)
            fields = version_fields(path, (digest, len(data), False), base)
            author.holds[digest] = data
            for other in self.members:  # it reaches the others later, or never
                if self.rng.random() < 0.5:
                    when = self.now + self.rng.uniform(1, 120)
                    self.events.append((when, lambda m=other: m.holds.update({digest: data})))
        self.room.post(ROOM, FILE_VERSION, fields, author.peer.key)

    def tick(self) -> None:
        due = [event for event in self.events if event[0] <= self.now]
        self.events = [event for event in self.events if event[0] > self.now]
        for _, event in due:
            event()
        self.engine.ticker.links = {m.peer.node for m in self.members if m.online(self.now)}
        self.sync.tick(self.room)
        self.runner.tick_all(self.clock)
        self.clock.now += 1

    def differs(self) -> str:
        """How our folder differs from the room's files ("" when it doesn't)."""
        current = [e.current for e in self.room.manifest().values() if not e.deleted]
        wanted = {v.path: v.sha256 for v in current}
        found = scan_folder(self.folder).files.values()
        have = {f.path: sha((self.folder / f.path).read_bytes()) for f in found}
        wrong = {p for p in wanted.keys() | have.keys() if wanted.get(p) != have.get(p)}
        return ", ".join(sorted(wrong))

    def lost(self) -> list[str]:
        """Items whose text nobody edited or deleted, yet isn't in our folder."""
        found = scan_folder(self.folder).files.values()
        have = {sha((self.folder / f.path).read_bytes()) for f in found}
        replaced = {item for _, fields in self.room.items for item in fields["base"]}
        return [
            record.hash
            for record, fields in self.room.items
            if fields["sha256"] and record.hash not in replaced and fields["sha256"] not in have
        ]


def run_seed(seed: int, root, clock: Clock) -> None:
    world = World(seed, root, clock)
    for _ in range(world.rng.randint(4, 25)):
        world.events.append((world.rng.uniform(0, ACTIVE_S), world.change))
    restart_at = world.rng.uniform(0, ACTIVE_S)
    restarted = False
    while world.now < ACTIVE_S:
        if not restarted and world.now >= restart_at:
            world.restart()
            restarted = True
        world.tick()
    for member in world.members:
        member.away, member.loss = [], 0.0
    limit = world.now + SETTLE_LIMIT_S
    while world.now < limit and (world.events or world.differs()):
        for _ in range(10):
            world.tick()
    world.tick()
    assert not world.differs(), f"seed {seed}: never arrived: {world.differs()}"
    assert not world.lost(), f"seed {seed}: text gone: {world.lost()}"
    ours = [record for record, _ in world.room.items if record.author == US]
    assert not ours, f"seed {seed}: we posted {len(ours)} versions of our own"
    left = list(world.folder.rglob(".signal-part-*"))
    left += list(world.state_dir.glob("rooms/*/transfer/*.part"))
    assert not left, f"seed {seed}: temps left: {left}"


@pytest.fixture
def clock(monkeypatch) -> Clock:
    """The fetcher and runner on a fake clock; no fsync and no disk reserve, for speed."""
    clock = Clock()
    monkeypatch.setattr(fetch_module, "time", clock)
    monkeypatch.setattr(runner_module, "time", clock)
    monkeypatch.setattr(disk.os, "fsync", lambda fd: None)
    monkeypatch.setattr(disk, "DISK_RESERVE_BYTES", 0)
    return clock


@pytest.mark.parametrize("seed", SEEDS)
def test_everything_arrives_once_the_links_are_back(seed, tmp_path_factory, clock):
    run_seed(seed, tmp_path_factory.mktemp("r"), clock)
