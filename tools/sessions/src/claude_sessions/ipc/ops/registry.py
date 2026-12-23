"""Finds every daemon op: one `OP = OpSpec(...)` per module under ipc/ops/<group>/.

Adding an op means adding its file; nothing shared is edited. Discovery runs
once (op_registry is cached). The daemon loads it when dispatch is imported, so
a module without OP or a duplicate op name stops the daemon at start instead
of failing a request later.
"""

import importlib
import pkgutil
from functools import cache
from types import ModuleType

from claude_sessions.ipc.ops.spec import OpSpec


class OpRegistryError(RuntimeError):
    """An op module is missing OP, or two modules claim the same op name."""


def discover_ops(package: ModuleType) -> dict[str, OpSpec]:
    """Import every module in each group subpackage of package and collect their OPs.

    Args:
        package: A package whose subpackages are op groups (e.g. ipc.ops).
            Plain modules directly in it are helpers and are skipped.

    Returns:
        Op name to spec.

    Raises:
        OpRegistryError: A module has no OpSpec named OP, or a name is taken twice.
    """
    ops: dict[str, OpSpec] = {}
    for group in _subpackages(package):
        for info in pkgutil.iter_modules(group.__path__, f"{group.__name__}."):
            spec = _op_of(importlib.import_module(info.name))
            if spec.name in ops:
                raise OpRegistryError(f"op {spec.name!r} is defined twice (again in {info.name})")
            ops[spec.name] = spec
    return ops


@cache
def op_registry() -> dict[str, OpSpec]:
    """Every op under claude_sessions.ipc.ops, discovered on first call (see discover_ops)."""
    return discover_ops(importlib.import_module("claude_sessions.ipc.ops"))


def _subpackages(package: ModuleType) -> list[ModuleType]:
    """The group packages directly inside package, imported, in name order."""
    infos = pkgutil.iter_modules(package.__path__, f"{package.__name__}.")
    return [importlib.import_module(info.name) for info in sorted(infos) if info.ispkg]


def _op_of(module: ModuleType) -> OpSpec:
    """The module's OP, checked to be an OpSpec."""
    spec = getattr(module, "OP", None)
    if not isinstance(spec, OpSpec):
        raise OpRegistryError(f"{module.__name__} has no OP = OpSpec(...)")
    return spec
