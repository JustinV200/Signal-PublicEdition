"""The skills catalog: every installed skill with its source and name checks.

Public API: `list_skills(sources, command_names)` and `default_sources(repo_root, home)`;
for the skill import, the name rule `NAME_PATTERN`, `parse_frontmatter`, `SKILL_FILE` and
the user source's label `USER_SOURCE`, and `loose_name_reason`, which refuses a frontmatter
a YAML reader could name differently.
Depends on nothing outside the standard library.
"""

from collections.abc import Iterable
from typing import Any

from signal_console.skills.catalog.frontmatter import parse_frontmatter
from signal_console.skills.catalog.name_key import loose_name_reason
from signal_console.skills.catalog.names import NAME_PATTERN, mark_names
from signal_console.skills.catalog.sources import (
    SKILL_FILE,
    USER_SOURCE,
    SkillSource,
    default_sources,
    read_source,
)

__all__ = [
    "NAME_PATTERN",
    "SKILL_FILE",
    "USER_SOURCE",
    "SkillSource",
    "default_sources",
    "list_skills",
    "loose_name_reason",
    "mark_skills",
    "parse_frontmatter",
    "read_skills",
]


def list_skills(
    sources: list[SkillSource], command_names: Iterable[str] = ()
) -> list[dict[str, Any]]:
    """Every skill in the sources, each marked valid and unique (see names.mark_names).

    Args:
        sources: The folders to read, in the order the rows come out.
        command_names: Command names to clash-check against.
    """
    return mark_skills(read_skills(sources), command_names)


def read_skills(sources: list[SkillSource]) -> list[dict[str, Any]]:
    """Every skill folder's row from the sources, not yet name-checked (read the disk once)."""
    return [row for source in sources for row in read_source(source)]


def mark_skills(
    rows: list[dict[str, Any]], command_names: Iterable[str] = ()
) -> list[dict[str, Any]]:
    """Copies of `read_skills` rows with `valid`, `unique` and `problem` added.

    The rows passed in stay unmarked, so they can be marked again with other command names.
    """
    marked = [dict(row) for row in rows]
    mark_names(marked, command_names)
    return marked
