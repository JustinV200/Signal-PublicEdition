"""Fixtures shared by sleepmode's tests."""

from types import SimpleNamespace

import pytest
from support.guard import block_real_pc

from sleepmode.lighting import switch


@pytest.fixture(autouse=True)
def no_real_pc(monkeypatch, tmp_path):
    """Real windows, displays, lights, timers, keepers and the log are out of reach."""
    touched = block_real_pc(monkeypatch, tmp_path)
    yield touched
    assert not touched, f"the test reached the real PC: {touched}"


@pytest.fixture
def windows_lighting(monkeypatch) -> None:
    """Lighting picks its Windows backends on any OS, for tests that drive them with fakes."""
    monkeypatch.setattr(switch, "sys", SimpleNamespace(platform="win32"))
