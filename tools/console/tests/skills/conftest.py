"""The `env` fixture: a fresh ImportEnv (fakes/skill_imports.py) over tmp_path."""

from pathlib import Path

import pytest
from fakes.skill_imports import ImportEnv


@pytest.fixture
def env(tmp_path: Path) -> ImportEnv:
    (tmp_path / "repo" / ".claude" / "skills").mkdir(parents=True)
    return ImportEnv(tmp_path)
