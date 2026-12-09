"""The daemon's local API: loopback only, bearer token required, pause/resume via the client."""

import asyncio
import json
from pathlib import Path

import pytest

from trading_desk.api import ApiClient, ApiClientError, ApiHandlers, serve_api, start_server
from trading_desk.daemon import BookStatus, DaemonState

TOKEN = "right-token"


def _handlers(state: DaemonState) -> ApiHandlers:
    """Handlers over a bare DaemonState (the daemon's own are in daemon/views.py)."""

    def status() -> dict:
        return {"books": [{"name": n, "paused": s.is_paused} for n, s in state.books.items()]}

    async def books() -> dict:
        return {"books": []}

    return ApiHandlers(status=status, books=books, set_paused=state.set_paused)


async def _get(port: int, authorization: str | None) -> tuple[int, bytes]:
    """One raw GET /status; (status code, body)."""
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    auth = f"Authorization: {authorization}\r\n" if authorization else ""
    writer.write(f"GET /status HTTP/1.1\r\nHost: x\r\n{auth}\r\n".encode())
    raw = await reader.read()
    writer.close()
    head, _, body = raw.partition(b"\r\n\r\n")
    return int(head.split()[1]), body


@pytest.mark.asyncio
async def test_token_required_and_loopback_only():
    server = await start_server(_handlers(DaemonState({"a": BookStatus()})), TOKEN)
    try:
        host, port = server.address
        assert host == "127.0.0.1"
        assert (await _get(port, None))[0] == 401
        assert (await _get(port, "Bearer wrong-token"))[0] == 401
        code, body = await _get(port, f"Bearer {TOKEN}")
        assert code == 200 and json.loads(body)["books"][0]["name"] == "a"
    finally:
        await server.close()


@pytest.mark.asyncio
async def test_pause_and_resume_flip_state_through_the_client(tmp_path: Path):
    state = DaemonState({"a": BookStatus(), "b b": BookStatus()})
    client = ApiClient(tmp_path)
    async with serve_api(_handlers(state), tmp_path):
        await asyncio.to_thread(client.set_paused, True, "b b")  # a name that needs quoting
        assert (state.books["a"].is_paused, state.books["b b"].is_paused) == (False, True)
        await asyncio.to_thread(client.set_paused, True)
        assert all(s.is_paused for s in state.books.values())
        await asyncio.to_thread(client.set_paused, False)
        assert not any(s.is_paused for s in state.books.values())
        with pytest.raises(ApiClientError, match="no book"):
            await asyncio.to_thread(client.set_paused, True, "nope")
    assert not (tmp_path / "api.json").exists()  # removed on the way out
