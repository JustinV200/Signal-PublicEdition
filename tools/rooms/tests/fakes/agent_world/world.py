"""The room everyone shares, and each PC's view of it behind a fake `RoomPort`.

Part of tests/fakes/agent_world. One true clock; a PC's wall clock can jump, its monotonic clock
never does. No threads, so a seed replays exactly. `World.point` is called around every save,
CLI call and post (port.py): a crash can be planned at any of them.
"""

import hashlib
import json
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace

from fakes.agent_world.port import ROOM, Port, Sessions
from fakes.agent_world.sessions import FakeSessions

from signal_rooms.agent import runner as runner_module
from signal_rooms.agent import state as state_module
from signal_rooms.agent.port import NotReady
from signal_rooms.agent.questions import AskerQuestions
from signal_rooms.agent.requests import Helper
from signal_rooms.agent.rules import Access
from signal_rooms.chat import Message
from signal_rooms.log.rules import MODE_LEVELS, RoomState, effective_mode

START = 1_000_000.0


class Crash(BaseException):  # noqa: N818 (not an error any code may catch)
    """The process dies here."""


@dataclass
class Item:
    """One signed item: its message, the stretch it was signed in and who holds it."""

    message: Message
    stretch: int
    seen: set[str]


class Pc:
    """One member's PC."""

    def __init__(self, world: "World", key: str) -> None:
        self.world, self.key = world, key
        self.offset = 0.0  # how wrong the wall clock is
        self.open_at = 0.0
        self.online = True
        self.signed_payer = False
        self.access = Access((), False, None, 0)
        self.state_dir = world.folder / key[:8]
        self.daemon = FakeSessions(world.now)
        self.restart()

    def restart(self) -> None:
        """A new process: the state is read from disk, everything in memory is gone."""
        self.state = state_module.AgentState(self.state_dir, ROOM)
        port, sessions = Port(self.world, self), Sessions(self.world, self.daemon)
        self.runner = runner_module.RoomRunner(
            port, self.state, sessions, self.wall, self.world.now
        )
        self.helper = Helper(port, self.state, sessions, self.wall, self.world.now)
        identity = SimpleNamespace(identity_public_key=self.key)
        context = SimpleNamespace(identity=identity)
        self.asker = AskerQuestions(context, lambda room: port, sessions, self.wall)

    def wall(self) -> float:
        return self.world.now() + self.offset

    def tick(self) -> None:
        """One runner and helper tick; a planned crash restarts the process."""
        try:
            self.runner.tick()
            try:
                facts = self.runner.port.facts(self.state, int(self.wall()))
            except NotReady:
                return
            self.helper.tick(facts)
            self.asker.tick_room(ROOM, "Den")
        except Crash:
            self.restart()


class World:
    """The room: the log state, the items and the PCs."""

    def __init__(self, folder: Path, names: str = "abc", mode: str = "full_trust") -> None:
        self.folder = folder
        self.time = START
        self.crash_in: int | None = None
        keys = [hashlib.sha256(n.encode()).hexdigest() for n in names]
        self.state = RoomState(
            ROOM,
            created=True,
            owner=keys[0],
            members={k: i for i, k in enumerate(keys)},
            mode=mode,
            admitted={k: k for k in keys},
        )
        self.items: list[Item] = []
        self.clears: list[int] = []  # the item count at each Clear
        self.pcs = {name: Pc(self, key) for name, key in zip(names, keys, strict=True)}

    def now(self) -> float:
        return self.time

    def point(self) -> None:
        if self.crash_in is not None:
            self.crash_in -= 1
            if self.crash_in < 0:
                self.crash_in = None
                raise Crash

    def able(self, key: str) -> bool:
        mode = effective_mode(self.state, key)
        return mode is not None and MODE_LEVELS[mode] >= MODE_LEVELS["read_only_agent"]

    def change(self, **changes) -> None:
        self.state = replace(self.state, **changes)

    def stretch_of(self, item: Item) -> int:
        return min(item.stretch, len(self.clears))  # a voided Clear gives its items back

    def sign(
        self,
        author,
        kind,
        text,
        ask=None,
        asker=None,
        runner=None,
        ts=None,
        request=None,
        extra=None,
    ) -> Message:
        """A new item; a reply, request or help belongs to its ask's stretch. Its author holds
        it at once."""
        number = len(self.items) + 1
        digest = hashlib.sha256(f"item {number}".encode()).hexdigest()
        ts = int(self.time) if ts is None else ts
        message = Message(
            digest,
            author,
            number,
            ts,
            int(self.time),
            kind,
            text,
            ask=ask,
            asker=asker,
            runner=runner,
            request=request,
            order_n=number,
            extra=extra,
        )
        stretch = len(self.clears)
        parent = ask or request or (extra or {}).get("question")
        if parent:
            stretch = next(i.stretch for i in self.items if i.message.hash == parent)
        self.items.append(Item(message, stretch, {author}))
        return message

    def ask(self, asker: str, runner: str, text: str = "hello") -> Message:
        """`asker`'s ask naming `runner`, dated by the asker's clock and delivered at once."""
        pc = next(p for p in self.pcs.values() if p.key == asker)
        message = self.sign(asker, "ask", text, runner=runner, ts=int(pc.wall()))
        self.items[-1].seen.update(p.key for p in self.pcs.values())
        return message

    def clear(self) -> None:
        self.clears.append(len(self.items))

    def deliver(self) -> None:
        """Every online PC gets every item."""
        online = {pc.key for pc in self.pcs.values() if pc.online}
        for item in self.items:
            item.seen |= online

    def run(self, seconds: float, step: float = 5.0) -> None:
        """Let time pass, ticking every online PC."""
        end = self.time + seconds
        while self.time < end:
            self.time += step
            self.deliver()
            for pc in self.pcs.values():
                if pc.online:
                    pc.tick()

    def answers(self, ask: str) -> list[str]:
        """The reply texts posted to `ask`, in order."""
        return [
            i.message.text for i in self.items if i.message.kind == "reply" and i.message.ask == ask
        ]


def fake_disk(monkeypatch, world_of) -> None:
    """Keep agent files in memory, with a crash point before and after each write. `world_of()`
    is the world running now."""
    files: dict = {}

    def write(path, data, owner_only=True):
        world_of().point()
        files[path] = json.dumps(data)
        world_of().point()

    def read(path):
        if path not in files:
            raise FileNotFoundError(path)
        return files[path]

    monkeypatch.setattr(state_module, "write_json_atomic", write)
    monkeypatch.setattr(state_module, "read_text", read)
