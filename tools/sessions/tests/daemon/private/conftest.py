"""Fixtures for private mode: git isolated, and a stand-in Ollama with one model."""

from pathlib import Path

import pytest
from support.git_repos import isolate_git
from support.local_kinds import Ollama
from support.openai_server import StandIn
from support.private_jobs import MODEL, use_local


@pytest.fixture(autouse=True)
def _git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    isolate_git(monkeypatch, tmp_path)


@pytest.fixture
def server(model_settings: Path):
    with StandIn([MODEL], kind=Ollama()) as stand_in:
        use_local(model_settings, stand_in.url)
        yield stand_in
