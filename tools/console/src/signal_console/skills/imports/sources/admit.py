"""`admit`, the step every import ends with (folder, git and Make one).

It names the skill (the requested name, else SKILL.md's `name`, else the source's),
holds that name to the rules (names.py), checks it against the agent's commands and
every installed skill, and puts the snapshot in quarantine, unreviewed.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from signal_console.skills.catalog import loose_name_reason, parse_frontmatter
from signal_console.skills.imports.commands import refuse_taken_name
from signal_console.skills.imports.limits import ImportRefused, taken_clash
from signal_console.skills.imports.snapshot import Snapshot
from signal_console.skills.imports.sources.names import (
    refuse_bad_name,
    refuse_more_than_a_skill,
    renamed,
    skill_text,
)

if TYPE_CHECKING:
    from signal_console.skills.imports import ImportContext


@dataclass(frozen=True)
class ImportRequest:
    """The owner's choices for one import.

    Attributes:
        name: Import under this name instead of the skill's own (a rename), or None.
        replace: Replace the user's skill or the waiting import that has the same name.
    """

    name: str | None = None
    replace: bool = False


async def admit(
    context: ImportContext,
    snapshot: Snapshot,
    source: str,
    fallback_name: str,
    request: ImportRequest,
) -> dict[str, Any]:
    """Name the snapshot, check the name and put it in quarantine (unreviewed).

    Args:
        context: Where things live.
        snapshot: The skill's files.
        source: Where it came from, in words ("folder C:\\...", "git https://...").
        fallback_name: The name when neither the request nor SKILL.md gives one.
        request: The name and replace choices.

    Returns:
        `{name, source, fileCount, digest, replaces}`; `replaces` is true when Approve
        would replace the user's installed skill of the same name.

    Raises:
        ImportRefused: No SKILL.md, a frontmatter that isn't plain, more than a skill
            (see refuse_more_than_a_skill), or files this PC can't store as they are.
        NameClash: A name that can't be installed, a command's name, or a taken one.
    """
    text = skill_text(snapshot)
    loose = loose_name_reason(text)
    if loose:
        raise ImportRefused(loose)
    declared = parse_frontmatter(text).get("name") or None
    name = request.name or declared or fallback_name
    refuse_bad_name(name)
    if declared and declared != name:
        snapshot = renamed(snapshot, text, name)
    refuse_more_than_a_skill(name, snapshot)
    rows = await asyncio.to_thread(context.catalog_rows)
    replaces = await refuse_taken_name(name, context.commands, rows, context.user_skills / name)
    if (replaces or name in context.pending.names()) and not request.replace:
        raise taken_clash(name)
    # save checks again under its lock: another import may have landed since the line above.
    await asyncio.to_thread(
        context.pending.save, name, snapshot, source, replace_waiting=request.replace
    )
    return {
        "name": name,
        "source": source,
        "fileCount": len(snapshot.files),
        "digest": snapshot.digest,
        "replaces": replaces,
    }
