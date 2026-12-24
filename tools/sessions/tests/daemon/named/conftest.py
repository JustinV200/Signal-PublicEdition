"""The rig the named manager tests share."""

from pathlib import Path

import pytest_asyncio
from support.named import NamedRig
from support.switching import turn_local_on


@pytest_asyncio.fixture
async def rig(daemon, repo: Path, setups_file: Path, model_settings: Path, monkeypatch):
    """One setup called Desk, not opened yet, with Claude and a local model on."""
    turn_local_on(model_settings, monkeypatch)
    one = NamedRig(daemon, repo, setups_file)
    await one.start()
    return one
