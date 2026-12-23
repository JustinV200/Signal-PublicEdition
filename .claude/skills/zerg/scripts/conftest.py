"""Test helpers for the zerg scripts: builders for units and graphs with boring fields filled."""

import sys
from pathlib import Path

import pytest

# The scripts import each other by bare name, so tests need this folder on the path.
sys.path.insert(0, str(Path(__file__).parent))


@pytest.fixture
def make_unit():
    """Factory: make_unit(uid, owns=(), deps=(), kind="code", model="sonnet", size="m")."""

    def build(uid, owns=(), deps=(), kind="code", model="sonnet", size="m"):
        return {
            "id": uid,
            "title": f"unit {uid}",
            "kind": kind,
            "owns": list(owns),
            "depends_on": list(deps),
            "model": model,
            "size": size,
            "acceptance": ["ok"],
            "verify": [],
        }

    return build


@pytest.fixture
def make_graph():
    """Factory: make_graph(*units) -> the graph.json dict."""

    def build(*units):
        return {"task": "t", "units": list(units)}

    return build
