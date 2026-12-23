"""Find the tool page providers: every module in a group package defines `PROVIDER`.

A group (`agents/`, later others) is a subpackage here; each non-underscore module in it
holds one provider as a module-level `PROVIDER`. Adding a tool's page data is a new module,
never an edit to a shared table. Discovery fails at start (ProviderRegistryError) on a
module with no `PROVIDER` or two modules for one tool, so a page can't silently vanish.
"""

import functools
import importlib
import pkgutil
from collections.abc import Mapping
from types import ModuleType

from signal_console.server.tool_pages.frame import Provider

# The frame is the shared code, not a group of providers.
NOT_A_GROUP = frozenset({"frame"})


class ProviderRegistryError(Exception):
    """A provider module breaks discovery's rules (raised at start, never per request)."""


def discover_providers(package: ModuleType) -> dict[str, Provider]:
    """Every provider the group packages under `package` define, by tool id.

    Args:
        package: The tool pages package (a fixture package in tests).

    Raises:
        ProviderRegistryError: A module has no `PROVIDER`, or two modules name one tool.
    """
    found: dict[str, Provider] = {}
    owners: dict[str, str] = {}
    for module in _provider_modules(package):
        provider = getattr(module, "PROVIDER", None)
        if provider is None:
            raise ProviderRegistryError(f"{module.__name__} defines no PROVIDER")
        if provider.tool in found:
            raise ProviderRegistryError(
                f"{provider.tool} is provided by both {owners[provider.tool]} and {module.__name__}"
            )
        found[provider.tool] = provider
        owners[provider.tool] = module.__name__
    return found


@functools.cache
def providers() -> Mapping[str, Provider]:
    """The console's providers by tool id (discovered once, on first use)."""
    return discover_providers(importlib.import_module(__package__))


def _provider_modules(package: ModuleType) -> list[ModuleType]:
    """The non-underscore modules of every group subpackage, in name order."""
    prefix = package.__name__ + "."
    modules: list[ModuleType] = []
    groups = sorted(
        (info for info in pkgutil.iter_modules(package.__path__, prefix) if info.ispkg),
        key=lambda info: info.name,
    )
    for group in groups:
        if group.name.removeprefix(prefix) in NOT_A_GROUP:
            continue
        group_package = importlib.import_module(group.name)
        names = sorted(
            info.name
            for info in pkgutil.iter_modules(group_package.__path__, group.name + ".")
            if not info.name.rsplit(".", 1)[-1].startswith("_")
        )
        modules.extend(importlib.import_module(name) for name in names)
    return modules
