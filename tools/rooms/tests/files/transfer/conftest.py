"""Fixtures for the transfer tests: a fresh room with a FileSync."""

import pytest
from fakes.transfer_env import Env


@pytest.fixture
def env(tmp_path):
    return Env(tmp_path)
