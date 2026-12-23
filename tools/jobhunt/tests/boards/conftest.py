"""No board test may reach a real job site; scans read sample values from a tmp config."""

import urllib.request
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Fail any real request."""

    def refuse(*_args, **_kwargs):
        raise AssertionError("a test tried to use the network")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)


@pytest.fixture(autouse=True)
def sample_config(tmp_paths):
    """A tmp config.toml holding the sample scan values."""
    sample = Path(__file__).parents[1] / "sample-config.toml"
    (tmp_paths / "config.toml").write_text(sample.read_text("utf-8"), encoding="utf-8")
