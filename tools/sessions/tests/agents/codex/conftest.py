import asyncio
import sys
from pathlib import Path

import pytest_asyncio
from support.codex_harness import CodexHarness, only_new_processes

# Codex agents run on Linux only, and the fake gets the environment allowlist.
collect_ignore_glob = ["test_*.py"] if sys.platform == "win32" else []


@pytest_asyncio.fixture
async def make_codex(tmp_path: Path, monkeypatch):
    """Builds harnesses on the fake and closes them after the test."""
    only_new_processes(monkeypatch)
    made: list[CodexHarness] = []

    def make(spec: dict | None = None, **settings) -> CodexHarness:
        folder = tmp_path / f"agent-{len(made)}"
        folder.mkdir()
        made.append(CodexHarness(folder, spec, **settings))
        return made[-1]

    yield make
    await asyncio.gather(*(harness.close() for harness in made))


@pytest_asyncio.fixture
async def codex(make_codex):
    """One started session."""
    harness = make_codex()
    await harness.start()
    return harness
