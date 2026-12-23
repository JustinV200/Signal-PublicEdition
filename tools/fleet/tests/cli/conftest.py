"""The guard, and two made-up PCs."""

import pytest
from support.disk_pcs import put
from support.fleet_pcs import Pair
from support.guard import real_calls  # noqa: F401  (an autouse fixture)

from signal_fleet.place import targets


@pytest.fixture
def pair(tmp_path, monkeypatch) -> Pair:
    """The old and the new PC, with git cut off from the user's own configuration."""
    config = put(tmp_path / "gitconfig", "[user]\n\tname = t\n\temail = t@localhost\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setattr(targets, "SPARE_BYTES", 0)
    return Pair(tmp_path)
