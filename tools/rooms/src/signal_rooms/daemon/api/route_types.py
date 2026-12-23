"""Route, Caller and CallerRefused: the types a route module is written in.

A route module (`daemon/api/routes/<feature>.py`) declares `ROUTES: list[Route]`. Every signing
route uses CONSOLE_ONLY, so the CLI's token can never sign (signing is human-only).
"""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from signal_rooms.daemon.context import DaemonContext


class Caller(StrEnum):
    """Who sent a request, decided by which of the daemon's two tokens it carried."""

    CLI = "cli"
    CONSOLE = "console"


ANY_CALLER = frozenset({Caller.CLI, Caller.CONSOLE})
CONSOLE_ONLY = frozenset({Caller.CONSOLE})

# Blocking: runs on a worker thread. Raises ServiceError for a 400.
Handler = Callable[["DaemonContext", dict[str, Any]], dict[str, Any]]


@dataclass(frozen=True)
class Route:
    """One daemon route: its path, handler and who may call it."""

    path: str
    handler: Handler
    callers: frozenset[Caller] = ANY_CALLER


class CallerRefused(Exception):
    """The route needs the console token (the server replies 403)."""
