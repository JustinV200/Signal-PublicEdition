"""Fakes for the outside trigger tests: Sources where every reach is a fake, and a fake web."""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import pytest

from signal_scheduler.triggers.world import Sources
from signal_scheduler.triggers.world.web import Response, Target, WebNet

NOW = datetime(2026, 12, 15, 12, 0).astimezone()
PUBLIC_IP = "93.184.215.14"


def _never(*args: object) -> object:
    raise AssertionError(f"unexpected call {args}")


@pytest.fixture
def make_sources(tmp_path: Path) -> Callable[..., Sources]:
    """Sources with nothing real behind them; keyword arguments replace any field."""

    def build(**parts: object) -> Sources:
        base = {
            "now": NOW,
            "run_tool": _never,
            "run_gh": _never,
            "run_command": _never,
            "web": WebNet(_never, _never),
            "state_dir": tmp_path,
            "roots": (tmp_path,),
        }
        return Sources(**{**base, **parts})

    return build


@pytest.fixture
def make_net() -> Callable[..., tuple[WebNet, list[Target]]]:
    """A fake web: pages by "host/path" (each a Response), names resolving through
    `names` (else to PUBLIC_IP), and `peer` to fake the address a reply really came from.
    Returns the net and the list of requests it got."""

    def build(
        pages: dict[str, Response],
        names: dict[str, list[str]] | None = None,
        peer: str | None = None,
    ) -> tuple[WebNet, list[Target]]:
        requests: list[Target] = []

        def request(target: Target) -> Response:
            requests.append(target)
            reply = pages[f"{target.host}{target.path}"]
            if peer is None:
                return reply
            return Response(reply.status, reply.location, reply.content_type, reply.body, peer)

        def resolve(host: str, port: int) -> list[str]:
            return (names or {}).get(host, [PUBLIC_IP])

        return WebNet(resolve, request, clock=lambda: 0.0), requests

    return build


def page(body: str, status: int = 200, location: str | None = None) -> Response:
    """An HTML reply from PUBLIC_IP."""
    return Response(status, location, "text/html; charset=utf-8", body.encode(), PUBLIC_IP)


@pytest.fixture
def make_page() -> Callable[..., Response]:
    """page() as a fixture, since tests can't import from conftest."""
    return page
