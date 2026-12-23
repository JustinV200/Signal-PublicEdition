"""The local endpoint: only loopback, nothing followed, no cloud model listed."""

import asyncio
import time

import pytest
from support.local_kinds import LmStudio, Ollama
from support.openai_server import StandIn

from claude_sessions.agents.local import (
    EndpointDown,
    LocalModel,
    check_endpoint,
    endpoint,
    list_local,
    read_server,
)
from claude_sessions.models import ModelRefused

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize(
    "url",
    [
        "http://192.168.1.10:11434",
        "http://0.0.0.0:11434",
        "http://127.0.0.1.evil.com",
        "http://localhost.evil.com:11434",
        "http://user@127.0.0.1:11434",
        "http://127.0.0.1:11434@evil.com",
        "https://127.0.0.1:11434",
        "http://2130706433:11434",
        "http://127.0.0.1:11434/other",
        "http://127.0.0.1:11434?x=1",
        "http://127.0.0.1:11434#x",
        "http://127.0.0.1:99999",
        "127.0.0.1:11434",
    ],
)
async def test_only_loopback_accepted(url: str) -> None:
    with pytest.raises(ModelRefused):
        check_endpoint(url)
    with pytest.raises(ModelRefused):
        await list_local(url)


@pytest.mark.parametrize(
    ("typed", "used"),
    [
        ("http://localhost:11434/v1", "http://127.0.0.1:11434"),
        ("http://127.0.0.1:8080/v1/", "http://127.0.0.1:8080"),
        ("http://[::1]:11434", "http://[::1]:11434"),
    ],
)
async def test_loopback_addresses_are_normalised(typed: str, used: str) -> None:
    assert check_endpoint(typed) == used


@pytest.mark.parametrize(
    ("kind", "props", "server"),
    [
        (LmStudio(), None, "lm_studio"),
        (Ollama(), None, "ollama"),
        (None, b'{"default_generation_settings": {"n_ctx": 4096}}', "llama_cpp"),
        (None, None, "unknown"),
    ],
)
async def test_each_server_kind_is_named(kind, props: bytes | None, server: str) -> None:
    with StandIn(["m"], kind=kind) as stand_in:
        if props is not None:
            stand_in.replies["/props"] = (200, {}, props)
        listing = await read_server(stand_in.url)

    assert listing.server == server


async def test_redirect_not_followed(monkeypatch: pytest.MonkeyPatch) -> None:
    with StandIn(["elsewhere"]) as other, StandIn(["here"]) as server:
        moved = {"Location": f"{other.url}/v1/models"}
        server.replies["/v1/models"] = (302, moved, b"")
        monkeypatch.setenv("http_proxy", other.url)
        with pytest.raises(EndpointDown):
            await list_local(server.url)

    assert other.requests == []


async def test_cloud_models_left_out() -> None:
    models = ["ok:1b", "big:cloud", "big-CLOUD", "by-tag", "by-show", "no-tools"]
    ollama = Ollama(
        tags={"by-tag": {"remote_host": "https://ollama.com"}},
        shows={
            "by-show": {"capabilities": ["tools"], "remote_model": "big"},
            "no-tools": {"capabilities": ["embedding"]},
        },
    )
    with StandIn(models, kind=ollama) as server:
        found = await list_local(server.url)

    assert [model.id for model in found] == ["ok:1b"]


async def test_names_no_model_string_can_hold_are_reported() -> None:
    ids = ["v@q4", "/models/My x.gguf", "a..b", "", "x\u200b", "bad name:cloud"]
    with StandIn(ids) as server:
        listing = await read_server(server.url)

    assert [model.id for model in listing.models] == ["v@q4", "/models/My x.gguf"]
    # The cloud one is left out on purpose, so it is not reported.
    assert listing.unnameable == ("a..b", "x\u200b")


async def test_context_from_each_server_kind() -> None:
    ollama = Ollama(
        shows={"huge": {"capabilities": ["tools"], "model_info": {"x.context_length": 10**6}}},
        loaded={"loaded": 2048},
    )
    with StandIn(["plain", "loaded", "huge", "Huge"], kind=ollama) as server:
        found = {model.id: model for model in await list_local(server.url)}
    assert found["plain"] == LocalModel("plain", 4096, True, "digest-plain", "gguf", False)
    assert found["loaded"].is_loaded is True
    # Two names that differ only in case are two models.
    assert [found[name].context for name in ("loaded", "huge", "Huge")] == [2048, 131072, 4096]
    # Nothing but reads: a chat or load request would load a model. /api/show is one, by POST.
    common = {"/api/v0/models", "/v1/models", "/api/version"}
    assert {path for path, _ in server.requests} == common | {"/api/tags", "/api/ps", "/api/show"}
    assert {path for path, body in server.requests if body is not None} == {"/api/show"}

    with StandIn(["llama"]) as server:
        assert (await list_local(server.url))[0].context == 8192
        props = b'{"default_generation_settings": {"n_ctx": 16384}}'
        server.replies["/props"] = (200, {}, props)
        assert await list_local(server.url) == (LocalModel("llama", 16384, False, None, None),)
    assert {path for path, _ in server.requests} == common | {"/props"}
    assert all(body is None for _, body in server.requests)


async def test_one_model_the_server_cannot_describe_does_not_hide_the_rest() -> None:
    ollama = Ollama(shows={"gone": None, "broken": []})
    with StandIn(["ok", "gone", "broken", "also"], kind=ollama) as server:
        listing = await read_server(server.url)

    assert [model.id for model in listing.models] == ["ok", "also"]
    # A 404 means it is no longer there; a broken answer is worth a warning.
    assert listing.unreadable == ("broken",)


async def test_slow_server_times_out_without_blocking_the_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(endpoint, "LIST_TIMEOUT_S", 0.3)
    ticks = 0

    async def tick() -> None:
        nonlocal ticks
        while True:
            await asyncio.sleep(0.02)
            ticks += 1

    with StandIn(["m"]) as server:
        server.delays["/v1/models"] = 1.5
        ticker = asyncio.create_task(tick())
        started = time.monotonic()
        with pytest.raises(EndpointDown, match="didn't answer in time"):
            await list_local(server.url)
        ticker.cancel()
        waited = time.monotonic() - started

    assert waited < 1.2
    assert ticks >= 5


async def test_lm_studio_models() -> None:
    kind = LmStudio(
        {
            "loaded": {
                "state": "loaded",
                "loaded_context_length": 2048,
                "max_context_length": 262144,
            },
            "large": {"max_context_length": 262144, "type": "vlm"},
            "embed": {"type": "embeddings", "capabilities": None},
            "no-tools": {"capabilities": []},
            "far": {"remote_host": "elsewhere"},
            "silent": {"state": None, "capabilities": None, "max_context_length": None},
        }
    )
    with StandIn(["loaded", "large", "embed", "no-tools", "far", "silent"], kind=kind) as server:
        found = await list_local(server.url)

    assert found == (
        LocalModel("loaded", 2048, True, None, "gguf", True),
        LocalModel("large", 131072, True, None, "gguf", False),
        LocalModel("silent", 8192, False, None, "gguf", None),
    )
    # One read and nothing else: a chat or load request would load a model.
    assert server.requests == [("/api/v0/models", None)]


@pytest.mark.parametrize(
    ("path", "reply"),
    [
        ("/v1/models", (200, {}, b"<html>")),
        ("/v1/models", (200, {}, b"[1]")),
        ("/v1/models", (200, {}, b'{"data": 5}')),
        ("/v1/models", (200, {}, b'{"data": []}' + b" " * (2 * 1024 * 1024))),
        ("/v1/models", (500, {}, b"{}")),
        # A broken LM Studio must not be read as plain: its embedding models would show.
        ("/api/v0/models", (500, {}, b"{}")),
        # A broken Ollama must not be read as some other server: its cloud checks would go.
        ("/api/version", (500, {}, b"{}")),
    ],
)
async def test_down_or_garbage_raises_endpoint_down(path: str, reply: tuple) -> None:
    with StandIn(["m"], kind=Ollama()) as server:
        server.replies[path] = reply
        with pytest.raises(EndpointDown):
            await list_local(server.url)
    # The same address, now with nothing listening.
    with pytest.raises(EndpointDown, match="No local model is running at 127.0.0.1"):
        await list_local(server.url)
