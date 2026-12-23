"""An extra's answer, and the page's JSON made from answers: the one rule for "couldn't check".

Part of rooms/reads/calls. `RoomReads.maybe` hands out an `Answer`, never the reply itself.
The page's fields are made from answers with `checked`, and `page_json` writes the names of
those whose answer isn't known into `unchecked`, so no read keeps such a list itself.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from signal_console.rooms import RoomsError


@dataclass(frozen=True)
class Answer:
    """What an extra read gave.

    Don't read `value` in a read: use `checked`, or `hint`.

    Attributes:
        value: The reply, or None without one.
        is_known: False when the daemon couldn't say, or not all of it.
        error: Why there is no value, when the read failed.
    """

    value: Any
    is_known: bool = True
    error: RoomsError | None = None

    def hint(self, build: Callable[[Any], Any]) -> Any:
        """`build(value)` without naming a field in `unchecked`.

        Only for a value that says by itself that it isn't known (a person's name turns into
        "someone") or that has another true source.
        """
        return build(self.value)


UNKNOWN = Answer(None, is_known=False)
NONE = Answer(None)  # known: there is nothing


@dataclass(frozen=True)
class Field:
    """One field of the page's JSON, and whether it could be checked.

    `name` is what `unchecked` calls it, when that isn't the field's own name.
    """

    value: Any
    is_known: bool
    name: str | None = None


def checked(build: Callable[..., Any], *answers: Answer, name: str | None = None) -> Field:
    """`build(value, ...)` of the answers' values: known when every answer is.

    `build` gets None for an answer without a value and returns the field's empty value then.
    """
    value = build(*(answer.value for answer in answers))
    return Field(value, all(answer.is_known for answer in answers), name)


def page_json(**fields: Any) -> dict[str, Any]:
    """The fields as JSON, with `unchecked`: the names of the ones that couldn't be checked."""
    shown = {key: f.value if isinstance(f, Field) else f for key, f in fields.items()}
    unknown = [
        f.name or key for key, f in fields.items() if isinstance(f, Field) and not f.is_known
    ]
    return {**shown, "unchecked": unknown}
