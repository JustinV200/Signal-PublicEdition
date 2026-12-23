"""Action kinds: what each action looks like, and the modules that run them.

Only `schemas.py` registers action kinds, in its `KINDS: dict[str, ActionKind]`. Modules
that run an action (`prompt_main.py`, and k05's `start_manager.py` and the rest) export
`RUNNERS: dict[str, Runner]` instead, keyed by kind name, and `action_runners()` finds
them by discovery (pkgutil), so a new runner module needs no edit here or in `schemas.py`.

Public API: ActionKind, action_kinds(), action_kind(name), action_runners(), Runner,
RunContext, RunOutcome, agent_link, ActionError, ActionSkipped.
"""

import importlib
import pkgutil
from functools import cache

from signal_scheduler.actions.kind import ActionKind
from signal_scheduler.actions.runner import (
    ActionError,
    ActionSkipped,
    RunContext,
    Runner,
    RunOutcome,
    agent_link,
)
from signal_scheduler.actions.schemas import KINDS

__all__ = [
    "ActionError",
    "ActionSkipped",
    "ActionKind",
    "RunContext",
    "RunOutcome",
    "Runner",
    "action_kind",
    "action_kinds",
    "action_runners",
    "agent_link",
]


def action_kinds() -> dict[str, ActionKind]:
    """Every action kind's schema, by name."""
    return KINDS


def action_kind(name: str) -> ActionKind | None:
    """The action kind called `name`, or None if there's no such kind."""
    return KINDS.get(name)


@cache
def action_runners() -> dict[str, Runner]:
    """Every action runner, by kind name, from each module's RUNNERS.

    Raises:
        ValueError: Two modules register a runner for the same kind.
    """
    runners: dict[str, Runner] = {}
    for module in pkgutil.iter_modules(__path__):
        found = getattr(importlib.import_module(f"{__name__}.{module.name}"), "RUNNERS", {})
        for name, runner in found.items():
            if name in runners:
                raise ValueError(f"action kind {name!r} has two runners")
            runners[name] = runner
    return runners
