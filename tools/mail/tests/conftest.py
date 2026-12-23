"""Shared fixtures: GmailClient's GET retries run without waiting, and the owner's own
address is an invented one in a temporary file, never the real one."""

from pathlib import Path

import pytest
from support.fakes import OWN_ADDRESS

from mail_tool.config import paths
from mail_tool.gmail import client


@pytest.fixture(autouse=True)
def no_retry_waits(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(client, "RETRY_DELAYS_S", (0.0, 0.0))


@pytest.fixture(autouse=True)
def own_address_file(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """The temporary owner-address file, holding OWN_ADDRESS."""
    path = tmp_path_factory.mktemp("state") / "owner-address.txt"
    path.write_text(f"{OWN_ADDRESS}\n", encoding="utf-8")
    monkeypatch.setattr(paths, "OWNER_ADDRESS_PATH", path)
    return path
