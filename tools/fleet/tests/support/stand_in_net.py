"""A stand-in tailnet over plain HTTP on 127.0.0.1, adding the login header Serve would add.

Only under tests/: the package itself can build nothing but TailscaleNet.
"""

import http.client
from collections.abc import Iterator
from contextlib import contextmanager

from signal_fleet.link import Me, PeerPc

LOGIN = "owner@example.com"
NEW_PC = Me(name="beta", dns_name="beta.tail.test", login=LOGIN, user_id=1)
BETA = PeerPc("beta", NEW_PC.dns_name, "127.0.0.1", "beta-id", "linux", True, "")


class StandInNet:
    """`Net` for tests. `port` is where connect() goes; publish() sets it."""

    def __init__(self) -> None:
        self.port = 0
        self.cut_after: int | None = None  # drop one connection after this many bytes
        self.connections = 0

    def me(self) -> Me:
        return NEW_PC

    def my_other_pcs(self) -> list[PeerPc]:
        return [BETA]

    @contextmanager
    def publish(self, port: int) -> Iterator[None]:
        self.port = port
        yield

    def connect(self, pc: PeerPc, timeout_s: float) -> http.client.HTTPConnection:
        self.connections += 1
        return _Connection(self, timeout_s)


class _Connection(http.client.HTTPConnection):
    def __init__(self, net: StandInNet, timeout_s: float) -> None:
        super().__init__("127.0.0.1", net.port, timeout=timeout_s)
        self._net = net

    def request(self, method, url, body=None, headers=None, **kwargs) -> None:
        headers = {**(headers or {}), "Tailscale-User-Login": LOGIN}
        super().request(method, url, body=body, headers=headers, **kwargs)

    def send(self, data) -> None:
        net = self._net
        if net.cut_after is not None:
            net.cut_after -= len(data)
            if net.cut_after < 0:
                net.cut_after = None
                self.close()
                raise ConnectionResetError("the link dropped")
        super().send(data)
