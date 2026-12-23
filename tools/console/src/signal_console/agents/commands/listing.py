"""The composer's command list: the agent's commands plus the catalog's skills, one row each."""

import asyncio
from typing import Any

from signal_console.agents.client import DaemonClient
from signal_console.skills.catalog import SkillSource, mark_skills, read_skills

SKILL_KIND = "skill"


async def command_list(
    daemon: DaemonClient, agent: str, sources: list[SkillSource]
) -> list[dict[str, Any]]:
    """The agent's command rows, then one row per catalog skill.

    A skill's `unique` covers clashes with the agent's command names and aliases
    (the catalog route doesn't know them, so they are merged here).

    Args:
        daemon: The sessions daemon client (its `commands` op).
        agent: The agent whose commands to list.
        sources: The skill folders to read.

    Returns:
        Rows with name, description, kind ("session", "prompt" or "skill"),
        supported, reason and aliases; a skill row adds summary, summaryFromDescription,
        source, path and unique.

    Raises:
        DaemonError: The daemon is unreachable or refused.
    """
    listed = (await daemon.commands(agent)).get("commands", [])
    raw_skills = await asyncio.to_thread(read_skills, sources)  # the folders are read once
    # The CLI lists installed skills as prompt commands too; the catalog row is the real
    # one (it has the source path), so a prompt row named like a skill goes, and one that
    # only has an alias like a skill loses that alias. Neither counts as a clash.
    skill_names = {skill["name"] for skill in raw_skills}
    commands = [row for row in (_without_skill(row, skill_names) for row in listed) if row]
    taken = [name for row in commands for name in (row["name"], *row.get("aliases", []))]
    # One pass: a name in `taken` makes that skill not unique.
    skills = mark_skills(raw_skills, taken)
    return [*commands, *(_skill_row(skill) for skill in skills)]


def _without_skill(row: dict[str, Any], skill_names: set[str]) -> dict[str, Any] | None:
    """The row minus any alias that is a skill's name; None for a prompt row named like a skill."""
    if row["kind"] != "prompt":
        return row
    if row["name"] in skill_names:
        return None
    return {**row, "aliases": [a for a in row.get("aliases", []) if a not in skill_names]}


def _skill_row(skill: dict[str, Any]) -> dict[str, Any]:
    """A catalog row as a command row; a badly named skill is listed but unsupported."""
    return {
        "name": skill["name"],
        "description": skill["description"],
        "summary": skill["summary"],
        "summaryFromDescription": skill["summaryFromDescription"],
        "kind": SKILL_KIND,
        "supported": skill["valid"],
        "reason": "" if skill["valid"] else skill["problem"],
        "aliases": [],
        "source": skill["source"],
        "path": skill["path"],
        "unique": skill["unique"],
    }
