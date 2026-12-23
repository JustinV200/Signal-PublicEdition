"""Commands tests never read the repo's real .env."""

import pytest

from signal_console.agents import messages


@pytest.fixture(autouse=True)
def owner_name(monkeypatch, tmp_path):
    monkeypatch.setattr(messages, "ENV_FILE_PATH", tmp_path / ".env")
