"""Route discovery and dispatch: every module in `daemon/api/routes/` adds its own routes.

`build_route_table` refuses a bad module loudly (the daemon won't start). `dispatch` checks the
caller's token class, then runs the handler on a worker thread, within the route's slots.
"""

import importlib
import pkgutil
import re
from collections.abc import Iterable
from functools import partial
from types import ModuleType
from typing import Any

from signal_rooms.daemon.api.dm_gate import refuse_outside_dms
from signal_rooms.daemon.api.request import Request
from signal_rooms.daemon.api.route_slots import RouteSlots
from signal_rooms.daemon.api.route_types import CONSOLE_ONLY, Caller, CallerRefused, Route
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import ServiceError

ROUTES_PACKAGE = "signal_rooms.daemon.api.routes"
PATH_PATTERN = re.compile(r"^/[a-z0-9_/-]+$")


class RouteTableError(RuntimeError):
    """A route module is missing ROUTES, has a bad path or repeats a path."""


def discover_route_modules(package: str = ROUTES_PACKAGE) -> list[ModuleType]:
    """Import every public module of `package`, sorted by name."""
    root = importlib.import_module(package)
    names = sorted(
        info.name for info in pkgutil.iter_modules(root.__path__) if not info.name.startswith("_")
    )
    return [importlib.import_module(f"{package}.{name}") for name in names]


def build_route_table(modules: Iterable[ModuleType]) -> dict[str, Route]:
    """Collect every module's ROUTES into {path: Route}.

    Raises:
        RouteTableError: A module has no ROUTES list, a bad path, or a path already taken.
    """
    table: dict[str, Route] = {}
    for module in modules:
        routes = getattr(module, "ROUTES", None)
        if not isinstance(routes, list):
            raise RouteTableError(f"{module.__name__} has no ROUTES list")
        for route in routes:
            if not PATH_PATTERN.fullmatch(route.path):
                raise RouteTableError(f"{module.__name__}: bad route path {route.path!r}")
            if route.path in table:
                raise RouteTableError(f"{module.__name__}: duplicate route path {route.path}")
            table[route.path] = route
    return table


async def dispatch(
    table: dict[str, Route], context: DaemonContext, request: Request, slots: RouteSlots
) -> dict[str, Any]:
    """Run the route for `request.path` on a worker thread.

    Raises:
        ServiceError: Unknown route, a bad field, the operation was refused, or too many calls
            of this route are still running (400).
        CallerRefused: A console-only route called with the CLI token (403), unless the
            test-signing gate is fully on.
    """
    route = table.get(request.path)
    if route is None:
        raise ServiceError(f"no route {request.path}")
    if request.caller not in route.callers:
        cli_on_console_only = route.callers == CONSOLE_ONLY and request.caller == Caller.CLI
        if not (cli_on_console_only and context.test_signing):
            raise CallerRefused(request.path)
    return await slots.run(request.path, partial(_handle, route, context, request))


def _handle(route: Route, context: DaemonContext, request: Request) -> dict[str, Any]:
    """Run the handler, unless the request names a direct message it may not."""
    refuse_outside_dms(context, request)
    return route.handler(context, request.body)
