"""What a switch drags along: the tools a tool needs, and the tools that need it.

`needs` comes from data/tools.json (browser needs vault, mail-digest needs mail and
audiohub, ...). Both walks follow it all the way (a need of a need counts), so turning
something on never leaves it without what it runs on, and turning something off never
leaves a tool running on top of it.
"""

from collections.abc import Callable, Collection

from signal_setup import registry


def _reach(start: str, next_ids: Callable[[str], Collection[str]]) -> list[str]:
    """Every id reachable from `start` through `next_ids`, `start` left out, in walk order."""
    seen: list[str] = []
    todo = list(next_ids(start))
    while todo:
        tool_id = todo.pop(0)
        if tool_id != start and tool_id not in seen:
            seen.append(tool_id)
            todo += next_ids(tool_id)
    return seen


def inactive_needs(tool_id: str, inactive: Collection[str]) -> list[str]:
    """The tools `tool_id` needs (directly or through another) that are switched off."""
    needed = _reach(tool_id, lambda i: registry.by_id(i).needs)
    return [i for i in needed if i in inactive]


def active_dependents(
    tool_id: str, inactive: Collection[str], set_up: Collection[str]
) -> list[str]:
    """The set-up, Active tools that need `tool_id` (directly or through another)."""

    def needers(need: str) -> list[str]:
        return [t.id for t in registry.load() if need in t.needs]

    return [i for i in _reach(tool_id, needers) if i in set_up and i not in inactive]
