"""What changed between two Rules, and which changes let the browser do more.

The looser/stricter split is the security boundary of the rules editor: any
looser change needs the owner's Allow in the desktop dialog (rules/words.py shows
them), and the approved-rules record only lets a file through when it has none.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from browser_tool.rules.model import Rules

KIND_ADD = "add"
KIND_REMOVE = "remove"
KIND_SET = "set"

# List field -> True when ADDING an entry lets the browser do more (False: removing does).
_LIST_FIELDS = (
    ("allow", True),
    ("deny", False),
    ("always_confirm", False),
    ("patterns", False),
    ("no_confirm_origins", True),
)


@dataclass(frozen=True)
class Change:
    """One difference: `kind` add/remove (a list entry) or set (a single value)."""

    field: str
    kind: str
    value: str | bool | int
    previous: str | bool | int | None
    is_looser: bool


def _list_changes(old: Rules, new: Rules, field: str, add_is_looser: bool) -> list[Change]:
    before, after = getattr(old, field), getattr(new, field)
    removed = [
        Change(field, KIND_REMOVE, value, None, not add_is_looser)
        for value in before
        if value not in after
    ]
    added = [
        Change(field, KIND_ADD, value, None, add_is_looser)
        for value in after
        if value not in before
    ]
    return removed + added


def diff_rules(old: Rules, new: Rules) -> tuple[Change, ...]:
    """Every change from `old` to `new`.

    Order: allow_all, allow, deny, always_confirm, patterns, no_confirm_origins,
    confirm_timeout_s; within a list, removals then additions in list order. The
    timeout is never looser (an unanswered dialog always denies).
    """
    changes: list[Change] = []
    if old.allow_all != new.allow_all:
        changes.append(Change("allow_all", KIND_SET, new.allow_all, old.allow_all, new.allow_all))
    for field, add_is_looser in _LIST_FIELDS:
        changes += _list_changes(old, new, field, add_is_looser)
    if old.confirm_timeout_s != new.confirm_timeout_s:
        timeout = Change(
            "confirm_timeout_s", KIND_SET, new.confirm_timeout_s, old.confirm_timeout_s, False
        )
        changes.append(timeout)
    return tuple(changes)


def is_loosening(changes: Sequence[Change]) -> bool:
    """True when any change lets the browser do more."""
    return any(change.is_looser for change in changes)
