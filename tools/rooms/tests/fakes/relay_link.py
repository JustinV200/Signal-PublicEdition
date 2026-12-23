"""A FakeLink's member relay half: records the `relay_*` calls the RelayHost makes."""

from dataclasses import dataclass, field

from fakes.fake_link import FakeLink

from signal_rooms.sidecar import RelayStart, SidecarError


@dataclass
class RelayFake:
    """Wraps one install's FakeLink (`with_relay` swaps it in) and notes every relay call."""

    inner: FakeLink
    calls: list[tuple] = field(default_factory=list)
    running: dict[str, RelayStart] = field(default_factory=dict)
    routes: list[dict] = field(default_factory=list)
    clients: list[str] = field(default_factory=list)
    used: int | None = 0  # None: the sidecar can't say
    refuse_start: bool = False
    refuse_routes: bool = False  # any non-empty set

    def __getattr__(self, name: str) -> object:
        return getattr(self.inner, name)

    def relay_start(self, job: RelayStart) -> dict:
        self.calls.append(("start", job.room_id, set(job.members)))
        if self.refuse_start:
            raise SidecarError("couldn't open the relay port", 502)
        self.running[job.room_id] = job
        url = "https://127.0.0.1:7000"
        return {"relay_url": url, "local_url": url}

    def relay_stop(self, room_id: str) -> bool:
        self.calls.append(("stop", room_id))
        return self.running.pop(room_id, None) is not None

    def relay_list(self) -> list[dict]:
        return [
            {"room_id": room, "relay_url": "", "members": len(job.members), "clients": self.clients}
            for room, job in self.running.items()
        ]

    def relay_used_bytes(self) -> int:
        if self.used is None:
            raise SidecarError("slow", None)
        return self.used

    def relay_routes(self, routes: list[dict]) -> int:
        self.calls.append(("routes", len(routes)))
        if self.refuse_routes and routes:
            raise SidecarError("bad route", 400)
        self.routes = routes
        return len(routes)


def with_relay(node: object) -> RelayFake:
    """Give a cluster node's install a relay-capable link and return it."""
    fake = RelayFake(node.install.link)
    node.install.link = fake
    return fake
