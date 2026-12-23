"""ActionKind: what one action kind (prompt to main, start a manager...) tells the tool."""

from collections.abc import Callable
from dataclasses import dataclass

from signal_scheduler.checks import Errors


@dataclass(frozen=True)
class ActionKind:
    """One action kind's schema.

    Attributes:
        name: The value of the action's "kind".
        validate: Returns field errors for an action (keys relative to the action).
        describe: The action in words ("prompt to main").
    """

    name: str
    validate: Callable[[dict], Errors]
    describe: Callable[[dict], str]
