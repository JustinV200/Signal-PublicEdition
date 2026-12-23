"""The daemon's pin checks: what the page is told while a changed pin is checked again."""

import asyncio
import json
from pathlib import Path

import pytest
from support.openai_server import StandIn
from support.pinning import HERETIC, use

from claude_sessions.models import load_choices, parse_ref
from claude_sessions.models.pins import CantCheck, Checks

pytestmark = pytest.mark.asyncio

NAME = f"local/{HERETIC}"


def serve(server: StandIn, file: Path) -> None:
    file.parent.mkdir(exist_ok=True)
    server.replies["/props"] = (200, {}, json.dumps({"model_path": str(file)}).encode())


async def checked(checks: Checks) -> dict:
    checks.start(parse_ref(NAME), load_choices(), [HERETIC])
    while checks.state(NAME, None)["state"] == "checking":
        await asyncio.sleep(0.01)
    return checks.entry(NAME)


async def approved(model_settings: Path, server: StandIn, file: Path, checks: Checks):
    """Pin `file` and return the pin as the settings hold it."""
    file.parent.mkdir(exist_ok=True)
    file.write_bytes(b"GGUF1234")
    serve(server, file)
    use(model_settings, server.url)
    entry = await checked(checks)
    use(model_settings, server.url, {NAME: entry | {"uploader": "typed"}})
    pin = load_choices().abliterated.pins[NAME]
    assert checks.state(NAME, pin)["state"] == "pinned"
    return pin


async def test_a_renamed_file_asks_again(model_settings: Path, tmp_path: Path) -> None:
    checks, file = Checks(), tmp_path / "gguf" / "q.gguf"
    with StandIn([HERETIC]) as server:
        pin = await approved(model_settings, server, file, checks)
        moved = file.rename(file.with_name("renamed.gguf"))
        serve(server, moved)
        with pytest.raises(CantCheck):
            await checks.require(parse_ref(NAME), load_choices())

        entry = await checked(checks)

        assert checks.state(NAME, pin)["state"] == "to_approve"
        assert entry["files"][0]["path"] == "renamed.gguf"


@pytest.mark.parametrize("is_finished", [True, False])
async def test_cancelling_a_recheck_keeps_changed(
    model_settings: Path, tmp_path: Path, is_finished
) -> None:
    checks, file = Checks(), tmp_path / "gguf" / "q.gguf"
    with StandIn([HERETIC]) as server:
        pin = await approved(model_settings, server, file, checks)
        file.write_bytes(b"GGUF567890")
        with pytest.raises(CantCheck):
            await checks.require(parse_ref(NAME), load_choices())
        if is_finished:
            await checked(checks)
        else:
            checks.start(parse_ref(NAME), load_choices(), [HERETIC])

        checks.stop(NAME)

        assert checks.state(NAME, pin)["state"] == "changed"
