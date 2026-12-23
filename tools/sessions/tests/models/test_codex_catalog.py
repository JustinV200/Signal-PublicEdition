"""The Codex source in the model list, the menu and pick()'s inputs; with it off, nothing
asks Codex and nothing else changes."""

import pytest
from support.fakes import FakeAdapter

from claude_sessions.agents import RoutingAdapter
from claude_sessions.agents.codex import CodexStatus
from claude_sessions.models import ModelChoices, Ranking, RuleInputs, Source, catalog
from claude_sessions.models.picks import pick_inputs

pytestmark = pytest.mark.asyncio


class Codex(FakeAdapter):
    def __init__(self, status: CodexStatus) -> None:
        super().__init__()
        self.found, self.asked = status, 0

    async def status(self, *, is_fresh: bool = False) -> CodexStatus:
        self.asked += 1
        return self.found


SIGNED_IN = CodexStatus(True, ("gpt-6.2-sol",), None)
SIGNED_OUT = CodexStatus(False, (), "Not signed in. Run it.")


@pytest.fixture(autouse=True)
def _no_local_probe(monkeypatch) -> None:
    async def nothing(url: str, is_fresh: bool):
        return catalog._Local((), None)

    monkeypatch.setattr(catalog, "_ask_local", nothing)


async def _row(codex: Codex, is_on: bool, is_fresh: bool = False) -> dict:
    sources = {Source.CLAUDE: True, Source.CODEX: is_on, Source.LOCAL: False}
    router = RoutingAdapter({Source.CLAUDE: FakeAdapter(), Source.CODEX: codex})
    inputs = RuleInputs(ModelChoices(sources=sources), Ranking(), None)
    reply = await catalog.catalog(inputs, router, is_fresh=is_fresh)
    return next(row for row in reply["sources"] if row["source"] == "codex")


async def test_off_codex_is_never_asked_and_lists_nothing() -> None:
    codex = Codex(SIGNED_IN)
    row = await _row(codex, is_on=False)
    assert codex.asked == 0
    assert (row["models"], row["is_signed_in"], row["problem"], row["limits"]) == (
        [],
        None,
        None,
        [],
    )


async def test_check_again_asks_even_while_off() -> None:
    codex = Codex(SIGNED_IN)
    row = await _row(codex, is_on=False, is_fresh=True)
    assert codex.asked == 1 and row["is_signed_in"] is True
    assert [m["uses"] for m in row["models"]] == [[]]


async def test_on_codex_lists_its_models() -> None:
    row = await _row(Codex(SIGNED_IN), is_on=True)
    assert [m["ref"] for m in row["models"]] == ["codex/gpt-6.2-sol"]
    out = await _row(Codex(SIGNED_OUT), is_on=True)
    assert (out["is_signed_in"], out["problem"]) == (False, "Not signed in. Run it.")


async def test_pick_gets_codex_models_only_when_on_and_signed_in() -> None:
    router = RoutingAdapter({Source.CLAUDE: FakeAdapter(), Source.CODEX: Codex(SIGNED_IN)})
    assert await pick_inputs._codex_models(True, router) == ("gpt-6.2-sol",)
    assert await pick_inputs._codex_models(False, router) == ()
    out = RoutingAdapter({Source.CLAUDE: FakeAdapter(), Source.CODEX: Codex(SIGNED_OUT)})
    assert await pick_inputs._codex_models(True, out) == ()
    claude_only = RoutingAdapter({Source.CLAUDE: FakeAdapter()})
    assert await pick_inputs._codex_models(True, claude_only) == ()
