"""Two PCs joined by the real client and door: in-memory switches, real files in temp folders."""

import hashlib
from pathlib import Path

from support.fake_ops import NewOps, OldOps
from support.fake_pcs import ROOTS, World
from support.stand_in_net import BETA, NEW_PC, StandInNet

from signal_fleet.link import Client, Connection, Door, Gate, Routes
from signal_fleet.move import Arriving, Entry, Listing

SECRET = b'{"seed": "made-up-seed"}'


class Files(OldOps):
    """The old PC, listing the real files of a folder."""

    def __init__(self, world: World, folder: Path) -> None:
        super().__init__(world, world.a)
        self.folder = folder

    def collect(self) -> Listing:
        entries = tuple(
            Entry("signal", path.name, path.stat().st_size, path.stat().st_mtime_ns, False)
            for path in sorted(self.folder.iterdir())
        )
        return Listing(entries, (), ROOTS, ())

    # The Outbox.
    def source_path(self, entry: Entry) -> Path:
        return self.folder / entry.rel

    def rooms_secret(self) -> bytes:
        return SECRET

    def accounts_secret(self) -> None:
        return None


class Inbox:
    """Keeps what arrived, checking each hash as staging does."""

    def __init__(self, world: World) -> None:
        self.world = world
        self.files: dict[str, bytes] = {}
        self.secrets: list[bytes] = []
        self.listing_of = lambda: None  # set to the arrival's
        self.failure: OSError | None = None

    def store(self, entry: Entry, body) -> bool:
        if self.failure:
            raise self.failure
        data, digest = _read(body, entry.size), _read(body, 32)
        if len(data) != entry.size or hashlib.sha256(data).digest() != digest:
            return False
        self.files[entry.rel] = data
        self.world.b.staged[entry.key] = (entry.size, entry.mtime_ns)
        return True

    def store_bundle(self, n: int, body, size: int) -> bool:
        raise AssertionError("these moves have no repositories")

    def receive_rooms(self, payload: bytes) -> None:
        self.secrets.append(payload)
        self.world.b.arriving = True

    def receive_accounts(self, payload: bytes) -> None:
        self.secrets.append(payload)
        if self.failure:
            raise self.failure


def _read(body, count: int) -> bytes:
    data = b""
    while len(data) < count and (chunk := body.read(count - len(data))):
        data += chunk
    return data


class NewPc:
    """The new PC's side of the link."""

    def __init__(self) -> None:
        self.world = World()
        self.world.ready_digests = None
        self.net = StandInNet()
        self.codes: list[str] = []
        self.gate = Gate(self.codes.append)
        self.inbox = Inbox(self.world)
        self.arriving = Arriving(NewOps(self.world, self.world.b))
        self.door = Door(NEW_PC, self.gate, Routes(self.arriving, self.inbox), head="abc123")

    def connection(self, code: str | None = None) -> Connection:
        now = [0.0]  # simulated, so a link that stays down is given up at once

        def sleep(seconds: float) -> None:
            now[0] += seconds

        code = code or self.gate.code
        return Connection(self.net, BETA, code, clock=lambda: now[0], sleep=sleep)

    def client(self, old: Files) -> Client:
        return Client(self.connection(), old)
