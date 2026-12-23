"""Loads the folder's fake runner by path (tests/fakes is another package, so `fakes` is taken)."""

import importlib.util
from pathlib import Path

import pytest


@pytest.fixture
def fake_runner():
    """The FakeRunner class from this folder's fakes.py."""
    spec = importlib.util.spec_from_file_location(
        "setup_snapshot_fakes", Path(__file__).with_name("fakes.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.FakeRunner
