"""The model list: what is on, what is installed, and a broken local server in words."""

from pathlib import Path

import pytest
from support.fakes import FakeAdapter
from support.local_kinds import LmStudio, Ollama
from support.openai_server import StandIn

from claude_sessions.agents import NOT_INSTALLED_WORDS, RoutingAdapter
from claude_sessions.models import (
    ModelChoices,
    Ranking,
    RuleInputs,
    Source,
    catalog,
    read_ranking,
)
from claude_sessions.models.choices import LocalSettings

pytestmark = pytest.mark.asyncio

ROUTER = RoutingAdapter({Source.CLAUDE: FakeAdapter()})
# Where local agents can run, the local source's problem is the server's own.
WITH_LOCAL = RoutingAdapter({Source.CLAUDE: FakeAdapter(), Source.LOCAL: FakeAdapter()})


@pytest.fixture(autouse=True)
def _forget_probes() -> None:
    """A port can come round again, so no test reads another's look at the server."""
    catalog._seen.clear()


async def _list(url: str, ranking: Ranking | None = None, sources=None, router=ROUTER) -> dict:
    choices = ModelChoices(
        local=LocalSettings(url),
        sources=sources or ModelChoices().sources,
    )
    reply = await catalog.catalog(RuleInputs(choices, ranking or Ranking(), None), router)
    return {row["source"]: row for row in reply["sources"]}


async def test_claude_only_by_default() -> None:
    with StandIn(["m"]) as server:
        rows = await _list(server.url)

    assert [name for name, row in rows.items() if row["is_on"]] == ["claude"]
    assert {name for name, row in rows.items() if row["is_installed"]} == {"claude"}
    assert [name for name, row in rows.items() if any(m["uses"] for m in row["models"])] == [
        "claude"
    ]
    # Off, but still listed: Settings shows what switching it on would give.
    assert [model["ref"] for model in rows["local"]["models"]] == ["local/m"]
    labels = {model["ref"]: model["label"] for model in rows["claude"]["models"]}
    assert (labels["default"], labels["opus"]) == ("Claude's default", "Opus")


@pytest.mark.parametrize(
    ("url", "words"),
    [
        ("http://127.0.0.1:1", "No local model is running at 127.0.0.1:1."),
        ("http://10.0.0.1:11434", "The local endpoint has to be"),
        (None, "has no model Signal can use"),
    ],
)
async def test_down_server_becomes_a_problem(url: str | None, words: str) -> None:
    with StandIn([]) as server:
        rows = await _list(url or server.url, router=WITH_LOCAL)
        cannot_run = await _list(url or server.url)

    assert words in rows["local"]["problem"]
    assert rows["local"]["models"] == []
    assert rows["claude"]["models"]
    assert cannot_run["local"]["problem"] == NOT_INSTALLED_WORDS[Source.LOCAL]


async def test_a_model_left_out_is_a_warning() -> None:
    with StandIn(["ok", "x\u200b", "broken"], kind=Ollama(shows={"broken": []})) as server:
        rows = await _list(server.url)

    assert [model["ref"] for model in rows["local"]["models"]] == ["local/ok"]
    assert rows["local"]["warnings"] == [
        "The model 'x\\u200b' isn't listed: Signal can't use its name.",
        "The model 'broken' isn't listed: the server didn't describe it.",
    ]


LISTENS = "This model server is open to your network."
LM_STUDIO = LmStudio({"m": {"state": "loaded"}})


@pytest.mark.parametrize(
    ("is_open", "kind", "words"),
    [
        (True, LM_STUDIO, [f"{LISTENS} In LM Studio, turn off 'Serve on Local Network'."]),
        (True, Ollama(loaded={"m": 4096}), [LISTENS]),
        (False, LM_STUDIO, []),
    ],
)
async def test_loaded_state_and_the_open_network_warning(
    is_open: bool, kind: object, words: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def answers(url: str) -> bool:
        return is_open

    monkeypatch.setattr(catalog, "is_open_to_network", answers)
    with StandIn(["m"], kind=kind) as server:
        rows = await _list(server.url)

    assert rows["local"]["models"][0]["is_loaded"] is True
    assert rows["local"]["warnings"] == words
    assert rows["claude"]["warnings"] == []


async def test_tier_and_agent_ranked_shown(tmp_path: Path) -> None:
    table = tmp_path / "model-ranking.md"
    table.write_text(
        "| Model id | Provider | Tier | Reason | Source | Status |\n"
        "|---|---|---|---|---|---|\n"
        "| `m` | x | 5 | r | s | agent-ranked |\n"
        "| `n` | x | 4 | r | s | confirmed |\n",
        encoding="utf-8",
    )
    ranking = read_ranking(table)
    on = {source: True for source in Source}
    with StandIn(["m", "n", "unlisted"]) as server:
        rows = await _list(server.url, ranking, on)
        server.models.append("later")
        again = await _list(server.url, ranking, on)

    shown = [(m["label"], m["tier"], m["is_agent_ranked"]) for m in rows["local"]["models"]]
    assert shown == [
        ("m, local", 5, True),
        ("n, local", 4, False),
        ("unlisted, local", None, False),
    ]
    assert rows["local"]["models"][0]["uses"] == ["main", "manager", "helper"]
    assert again == rows  # The server is asked once in 15 s.
