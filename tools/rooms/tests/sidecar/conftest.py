"""Fixtures for the sidecar client tests."""

from collections.abc import Iterator

import pytest
from sidecar.stub_server import Stub, serve_stub

from signal_rooms.sidecar import HttpSidecarLink


@pytest.fixture
def stub() -> Iterator[tuple[HttpSidecarLink, Stub]]:
    """A real client pointed at a stub loopback server with canned replies."""
    with serve_stub() as pair:
        yield pair
