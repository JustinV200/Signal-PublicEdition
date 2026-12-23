"""create_manager against a stand-in local server: what is picked, refused and asked of it."""

import json
import socket
from collections.abc import Iterator
from pathlib import Path

import pytest
from support.fakes import FakeAdapter
from support.local_kinds import LmStudio
from support.openai_server import StandIn

from claude_sessions.agents import NOT_INSTALLED_WORDS, RoutingAdapter
from claude_sessions.agents.claude import ClaudeAdapter
from claude_sessions.ipc import DaemonRequestError
from claude_sessions.models import Source
from claude_sessions.models.picks import NOT_LOADED_WORDS

pytestmark = pytest.mark.asyncio

MODELS = ["cold", "warm", "warm-abliterated"]
LOADED = {"state": "loaded", "loaded_context_length": 4096}


@pytest.fixture
def lm_studio() -> Iterator[StandIn]:
    kind = LmStudio({"warm": LOADED, "warm-abliterated": LOADED})
    with StandIn(MODELS, kind=kind) as server:
        yield server


def use_local(model_settings: Path, url: str) -> None:
    on = {"claude": True, "local": True}
    local = {"base_url": url}
    model_settings.write_text(json.dumps({"version": 1, "sources": on, "local": local}))


async def add_local_adapter(daemon) -> None:
    daemon.adapter = RoutingAdapter(
        {Source.CLAUDE: ClaudeAdapter(daemon.factory), Source.LOCAL: FakeAdapter()}
    )
    await daemon.crash_and_restart()


async def test_prefer_local_needs_an_adapter_and_takes_the_loaded_model(
    daemon, repo: Path, model_settings, lm_studio: StandIn
) -> None:
    use_local(model_settings, lm_studio.url)
    daemon.adapter = RoutingAdapter({Source.CLAUDE: ClaudeAdapter(daemon.factory)})
    await daemon.crash_and_restart()
    args = {"repo": str(repo), "prompt": "a"}

    with pytest.raises(DaemonRequestError, match=NOT_INSTALLED_WORDS[Source.LOCAL]):
        await daemon.call("create_manager", prefer="local", **args)
    assert lm_studio.requests == []

    await add_local_adapter(daemon)
    picked = await daemon.call("create_manager", prefer="local", **args)
    named = await daemon.call("create_manager", model="local/cold", **args)

    assert (picked["model"], picked["model_label"]) == ("local/warm", "warm, local")
    assert named["model_why"].endswith(NOT_LOADED_WORDS)
    # Only U2's listing, which loads nothing.
    assert set(lm_studio.requests) <= {("/api/v0/models", None)}


@pytest.mark.parametrize("ask", [{"prefer": "local"}, {"model": "local/warm"}])
async def test_a_server_that_is_down_refuses_in_its_own_words(
    daemon, repo: Path, model_settings, ask
) -> None:
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    use_local(model_settings, f"http://127.0.0.1:{port}")
    await add_local_adapter(daemon)

    with pytest.raises(DaemonRequestError, match=f"at 127.0.0.1:{port}"):
        await daemon.call("create_manager", repo=str(repo), prompt="a", **ask)

    assert (await daemon.call("tree"))["managers"] == []


async def test_a_long_path_id_passes_create_manager_and_set_model(
    daemon, repo: Path, model_settings
) -> None:
    first, second = "/models/" + "a" * 492, "/models/" + "b" * 504  # 500 and 512 characters.
    with StandIn([first, second]) as server:
        use_local(model_settings, server.url)
        await add_local_adapter(daemon)

        made = await daemon.call(
            "create_manager", repo=str(repo), prompt="a", model=f"local/{first}"
        )
        await daemon.wait_for_state(made["id"], "idle")
        switched = await daemon.call("set_model", agent=made["id"], model=f"local/{second}")

    assert (made["model"], switched["model"]) == (f"local/{first}", f"local/{second}")
