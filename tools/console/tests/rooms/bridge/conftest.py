"""The bridge tests' fixture (fakes/rooms_bridge.py)."""

from pathlib import Path

import pytest
from fakes.rooms_bridge import Harness


@pytest.fixture
def harness(tmp_path: Path) -> Harness:
    return Harness(tmp_path)
