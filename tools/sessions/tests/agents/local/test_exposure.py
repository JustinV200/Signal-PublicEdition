"""The open-to-network check: only this PC's own addresses, a bare connect."""

import asyncio
import socket
import time
from types import SimpleNamespace

import pytest

from claude_sessions.agents.local import exposure

# A second loopback address stands in for the PC's network address: nothing is opened
# to the network and no firewall dialog appears.
STAND_IN_ADDRESS = "127.0.0.2"


def test_only_addresses_others_could_use(monkeypatch: pytest.MonkeyPatch) -> None:
    def entry(family: int, address: str) -> SimpleNamespace:
        return SimpleNamespace(family=family, address=address)

    interfaces = {
        "lo": [entry(socket.AF_INET, "127.0.0.1"), entry(socket.AF_INET6, "::1")],
        "eth": [
            entry(socket.AF_INET, "192.168.1.5"),
            entry(socket.AF_INET, "169.254.3.4"),
            entry(socket.AF_INET6, "fe80::1%12"),
            entry(-1, "aa-bb-cc-dd-ee-ff"),
        ],
    }
    monkeypatch.setattr(exposure.psutil, "net_if_addrs", lambda: interfaces)

    assert exposure.own_addresses() == ["192.168.1.5"]


@pytest.mark.asyncio
async def test_a_connect_that_hangs_is_given_up(monkeypatch: pytest.MonkeyPatch) -> None:
    async def hang(host: str, port: int) -> None:
        await asyncio.sleep(5)
        raise OSError

    monkeypatch.setattr(exposure, "own_addresses", lambda: [STAND_IN_ADDRESS])
    monkeypatch.setattr(asyncio, "open_connection", hang)
    started = time.monotonic()

    assert not await exposure.is_open_to_network("http://127.0.0.1:1234")
    assert time.monotonic() - started < 1


@pytest.mark.asyncio
async def test_open_only_when_an_own_address_answers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(exposure, "own_addresses", lambda: [STAND_IN_ADDRESS])
    with socket.socket() as listener:
        listener.bind((STAND_IN_ADDRESS, 0))
        listener.listen()
        url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        assert await exposure.is_open_to_network(url)

    assert not await exposure.is_open_to_network(url)
