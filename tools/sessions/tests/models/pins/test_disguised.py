"""An abliterated file or digest under a plain name is refused; a plain model still starts."""

from pathlib import Path

import pytest
from support.fake_lms import FakeStudio
from support.local_kinds import LmStudio, Ollama
from support.openai_server import StandIn
from support.pinning import HERETIC, pin, require, use

from claude_sessions.models import load_choices, parse_ref
from claude_sessions.models.pins import CantCheck, verify

pytestmark = pytest.mark.asyncio

MAIN = "m.gguf"
DISGUISED = "abliterated file under a normal name"


@pytest.mark.parametrize(
    ("repo", "marked"), [("Qwen-Abliterated-GGUF", []), ("plain", ["local/other"])]
)
@pytest.mark.parametrize("is_installed", [True, False])
async def test_another_abliterated_file_loaded_under_a_plain_id(
    model_settings: Path, tmp_path: Path, monkeypatch, repo, marked, is_installed
) -> None:
    studio = FakeStudio(tmp_path, monkeypatch)
    if is_installed:
        studio.add("example", {MAIN: 40})
    studio.add("other", {MAIN: 40}, repo=repo)
    studio.loaded([{"identifier": "example", "path": f"someone/{repo}/{MAIN}"}])
    kind = LmStudio({"example": studio.fields.get("example", {}) | {"state": "loaded"}})

    with StandIn(["example"], kind=kind) as server:
        use(model_settings, server.url, marked=marked)
        with pytest.raises(CantCheck, match=DISGUISED):
            await verify.require_pinned(parse_ref("local/example"), load_choices())


async def test_a_pinned_digest_under_a_plain_name(model_settings: Path) -> None:
    kind = Ollama(tags={"plain": {"digest": f"digest-{HERETIC}"}})
    with StandIn([HERETIC, "plain", "example"], kind=kind) as server:
        entry = await pin(model_settings, server.url, listed=()) | {"uploader": "typed"}
        use(model_settings, server.url)
        await verify.require_pinned(parse_ref("local/plain"), load_choices())  # Nothing pinned.

        use(model_settings, server.url, {f"local/{HERETIC}": entry})
        with pytest.raises(CantCheck, match=DISGUISED):
            await verify.require_pinned(parse_ref("local/plain"), load_choices())
        await require(model_settings, server.url, entry)
        await verify.require_pinned(parse_ref("local/example"), load_choices())
