"""Skill name rules: the allowed shape and clash marks across sources and commands."""

import re
from collections import Counter
from collections.abc import Iterable
from typing import Any

NAME_PATTERN = re.compile(r"[a-z0-9-]{1,64}")


def mark_names(rows: list[dict[str, Any]], command_names: Iterable[str] = ()) -> None:
    """Add `valid`, `unique` and `problem` (words, or "") to every row, in place.

    A name is valid when it matches [a-z0-9-]{1,64}. It is unique when no other
    row and no command in `command_names` uses it. A bad name is marked, never hidden.

    Args:
        rows: Catalog rows, each with a `name`.
        command_names: Command names the adapter reports (a clash with a skill is reported).
    """
    commands = {name.lower().lstrip("/") for name in command_names}
    # Checks run on the raw name (a row's `raw_name`, removed here so hostile text never
    # leaves); `name` is the cleaned text for display.
    raws = [row.pop("raw_name", row["name"]) for row in rows]
    counts = Counter(raws)
    for row, name in zip(rows, raws, strict=True):
        valid = NAME_PATTERN.fullmatch(name) is not None
        is_command = name in commands
        row["valid"] = valid
        row["unique"] = counts[name] == 1 and not is_command
        row["problem"] = _problem(name, valid, counts[name], is_command)


def _problem(name: str, valid: bool, count: int, is_command: bool) -> str:
    """The reason in words, or "" for a good name."""
    if not valid:
        return "The name must be 1 to 64 characters of a-z, 0-9 and -."
    if is_command:
        return f"The name '{name}' is also a command."
    if count > 1:
        return f"{count} skills share the name '{name}'."
    return ""
