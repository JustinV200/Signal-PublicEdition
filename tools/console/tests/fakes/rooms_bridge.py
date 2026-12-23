"""A RoomsBridge on a fake clock and a client that answers from a dict: no sockets, no sleeps."""

from pathlib import Path
from typing import Any

from fakes.rooms_samples import ROOM, SAM_KEY, admin_view

from signal_console.rooms import RoomsError, RoomsService
from signal_console.rooms.bridge import CURSOR_FILE, Clocks, RoomsBridge
from signal_console.rooms.errors import not_built
from signal_console.rooms.hold import Hold
from signal_console.rooms.leases import RoomLeases

WALL = 1_800_000_000.0


class StubClient:
    """`answers[path]` is a reply, a RoomsError to raise, or a function of the body."""

    def __init__(self) -> None:
        self.answers: dict[str, Any] = {}
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def read(self, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        body = dict(body or {})
        self.calls.append((path, body))
        answer = self.answers.get(path, not_built())
        if callable(answer):
            answer = answer(body)
        if isinstance(answer, RoomsError):
            raise answer
        return answer


class Harness:
    """One bridge and everything it said."""

    def __init__(self, folder: Path) -> None:
        self.now = 0.0
        self.viewers = True
        self.folder = folder
        self.client = StubClient()
        self.events: list[tuple[str, dict[str, Any]]] = []
        self.rows: list[tuple[str, str]] = []
        self.fails_to_record = False
        self.service = RoomsService(
            self.client,  # type: ignore[arg-type]
            None,  # type: ignore[arg-type]  # the bridge saves nothing of the page's
            RoomLeases(self._clock),
            lambda name, data: self.events.append((name, data)),
            Hold(2.0, self._clock),
        )
        self.bridge = self.new_bridge()

    def _clock(self) -> float:
        return self.now

    def _record(self, rows: list[tuple[str, str]]) -> None:
        if self.fails_to_record:
            raise RuntimeError("the activity log broke")
        self.rows.extend(rows)

    def new_bridge(self) -> RoomsBridge:
        """A bridge as after a restart, on the same cursor file."""
        clocks = Clocks(self._clock, lambda: WALL + self.now)
        return RoomsBridge(
            self.service,
            lambda: self.viewers,
            self._record,
            self.folder / CURSOR_FILE,
            clocks,
        )

    async def at(self, now: float) -> None:
        """Move the clock to `now` and tick."""
        self.now = now
        await self.bridge.tick()

    def watch(self) -> None:
        self.service.leases.renew(ROOM)

    def paths(self) -> list[str]:
        return [path for path, _ in self.client.calls]

    def said(self, name: str) -> list[dict[str, Any]]:
        """The data of each `name` event, without its id."""
        return [
            {k: v for k, v in data.items() if k != "id"} for n, data in self.events if n == name
        ]

    def forget(self) -> None:
        self.events.clear()
        self.rows.clear()
        self.client.calls.clear()


def feed_event(kind: str, **changes) -> dict:
    """One /events/list event from Sam, seen now."""
    data = changes.pop("data", {})
    return {
        "room": ROOM,
        "room_name": "Website project",
        "kind": kind,
        "who": SAM_KEY,
        "who_name": "Sam",
        "ts": 5,  # an old claim: it must never hold a notice back
        "seen_at": int(WALL),
        "data": data,
        **changes,
    }


def serve_feed(harness, *events: dict) -> None:
    """A feed that gives `events` once after the baseline."""

    def feed(body):
        if "since" not in body:
            return {"events": [], "cursor": "1.1", "more": False, "reset": False}
        page = [*events] if body["since"] == "1.1" else []
        return {"events": page, "cursor": "1.2", "more": False, "reset": False}

    harness.client.answers.update({"/events/list": feed, "/admin/view": admin_view()})


async def deliver(harness, *events: dict) -> None:
    """The baseline, then one feed page of `events` with no one watching."""
    serve_feed(harness, *events)
    harness.viewers = False
    await harness.at(0)
    await harness.at(30)
