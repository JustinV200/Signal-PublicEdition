"""The `repos` fixture for the update tests (helpers in tests/fakes/git_repos.py)."""

from pathlib import Path

import pytest
from fakes.git_repos import Repos, make_repos


@pytest.fixture
def repos(tmp_path: Path) -> Repos:
    """A fake public edition and a user's clone of it."""
    return make_repos(tmp_path)
