"""The console's route registry: every route module declares its routes and door (plan D12).

Each module under `server/routes/` has a module-level `ROUTES`, a tuple of
RouteSpec (a helper that serves no route says so with `ROUTES = ()`). The
local app registers every spec; the phone door registers only the `remote`
ones. So adding a route is a new module here, and never touches the app, the
phone door or a shared table. Discovery fails at start (RouteRegistryError)
on a module without `ROUTES`, a spec with no valid door, or a (method, path)
declared twice, so no route can reach the phone by accident.
"""

import functools
import importlib
import pkgutil
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from types import ModuleType

from aiohttp import web

# The phone door has the route too.
REMOTE = "remote"
# Only the local app has it; the phone door never does.
LOCAL = "local"
DOORS = frozenset({REMOTE, LOCAL})

Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]
# (method, path) as aiohttp names them.
Route = tuple[str, str]


class RouteRegistryError(Exception):
    """A route module breaks the registry's rules (raised at start, never per request)."""


@dataclass(frozen=True)
class RouteSpec:
    """One route a module declares.

    Attributes:
        method: The HTTP method ("GET", "POST").
        path: The URL path, as aiohttp takes it.
        handler: The request handler.
        door: REMOTE (the phone door has it too) or LOCAL (never on the phone).
    """

    method: str
    path: str
    handler: Handler
    door: str

    @property
    def route(self) -> Route:
        """The (method, path) this spec registers."""
        return (self.method, self.path)


def discover_routes(package: ModuleType) -> tuple[RouteSpec, ...]:
    """Every RouteSpec the modules under `package` declare, in module name order.

    Args:
        package: The routes package (a fixture package in tests).

    Raises:
        RouteRegistryError: A module has no ROUTES, a spec has no valid door,
            or a (method, path) is declared twice.
    """
    specs: list[RouteSpec] = []
    seen: dict[Route, str] = {}
    for module in _route_modules(package):
        for spec in _module_specs(module):
            if spec.route in seen:
                raise RouteRegistryError(
                    f"{spec.method} {spec.path} is declared by both {seen[spec.route]} "
                    f"and {module.__name__}"
                )
            seen[spec.route] = module.__name__
            specs.append(spec)
    return tuple(specs)


@functools.cache
def route_specs() -> tuple[RouteSpec, ...]:
    """The console's routes (discovered once, on the first app built)."""
    return discover_routes(importlib.import_module(__package__))


def remote_routes() -> frozenset[Route]:
    """The registered routes the phone door has too."""
    return frozenset(spec.route for spec in route_specs() if spec.door == REMOTE)


def local_only_routes() -> frozenset[Route]:
    """The registered routes the phone door never has."""
    return frozenset(spec.route for spec in route_specs() if spec.door == LOCAL)


def _route_modules(package: ModuleType) -> list[ModuleType]:
    """Every non-package module under `package` (subpackages included), but this one."""
    prefix = package.__name__ + "."
    names = sorted(
        info.name
        for info in pkgutil.walk_packages(package.__path__, prefix)
        if not info.ispkg and info.name != __name__
    )
    return [importlib.import_module(name) for name in names]


def _module_specs(module: ModuleType) -> tuple[RouteSpec, ...]:
    """A module's checked ROUTES."""
    routes = getattr(module, "ROUTES", None)
    if not isinstance(routes, tuple):
        raise RouteRegistryError(f"{module.__name__} has no ROUTES tuple (use () if it has none)")
    for spec in routes:
        if not isinstance(spec, RouteSpec):
            raise RouteRegistryError(f"{module.__name__}.ROUTES holds {spec!r}, not a RouteSpec")
        if spec.door not in DOORS:
            raise RouteRegistryError(
                f"{module.__name__}: {spec.method} {spec.path} has door {spec.door!r}, "
                f"not one of {sorted(DOORS)}"
            )
    return routes
