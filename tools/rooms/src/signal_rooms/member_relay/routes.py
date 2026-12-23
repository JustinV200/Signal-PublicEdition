"""Which routes to post: rooms take turns for the sidecar's few places.

Part of member_relay/. Pure functions; `RelayHost` gathers what goes in.
"""

from collections.abc import Iterable, Sequence
from itertools import zip_longest

MAX_ROUTES = 8  # the sidecar's limits
MAX_ROUTE_PEERS = 64


def take_turns[T](queues: Iterable[Sequence[T]]) -> list[T]:
    """One item from each queue in turn, so a long queue can't hold up the others."""
    return [item for turn in zip_longest(*queues) for item in turn if item is not None]


def build_routes(
    rooms: list[tuple[list[str], list[tuple[str, bytes]]]], turn: int
) -> tuple[list[dict], bool]:
    """The routes to post, and whether anything was left out.

    `rooms` holds each room's `(peers, [(relay url, cert)])`, the most important first.
    A route carries at most 64 peers; a bigger room's next 64 go in on each new `turn`,
    so the same ones aren't always left out.
    """
    queues = []
    cut = False
    for peers, relays in rooms:
        if len(peers) > MAX_ROUTE_PEERS:
            cut = True
            start = turn * MAX_ROUTE_PEERS % len(peers)
            peers = sorted((peers[start:] + peers[:start])[:MAX_ROUTE_PEERS])
        queues.append(
            [{"relay_url": url, "cert_der": cert, "peers": peers} for url, cert in relays]
        )
    routes = take_turns(queues)
    return routes[:MAX_ROUTES], cut or len(routes) > MAX_ROUTES
