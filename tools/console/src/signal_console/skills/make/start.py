"""Make one with Claude, step one: check `skill-creator` and frame the request (plan D11).

The console sends main a framed run of `skill-creator` marked scratch. The frame is
c03's skill frame (`agents.commands.framed_request`: the bound path, unique or not,
the idea as the arguments) plus one line telling main to give the job to a scratch
manager and what that manager must leave behind. watch.py picks it up from there.
"""

import dataclasses
from typing import Any

from signal_console.agents import ConsoleRequest
from signal_console.agents.commands import framed_request

SKILL_CREATOR = "skill-creator"
MAX_IDEA_CHARS = 2000
DRAFT_DIR = ".signal-skill-draft"
NOT_INSTALLED = (
    f"Make one needs the {SKILL_CREATOR} skill, and it isn't installed. "
    "Use Import to add it (a folder or a git URL), then try again."
)
# Part of the frame main hands on; the manager prompt (roles/manager_prompt.md) has the other half.
SCRATCH_LINE = (
    "scratch: yes. Give this to a manager created with scratch set. It writes the finished "
    f"skill to {DRAFT_DIR}/<name>/ in its worktree, reports 100% and stops."
    " Its SKILL.md frontmatter has a summary line: one plain sentence of at most 120 "
    "characters, with no colon in it."
)


class MakeRefused(ValueError):  # noqa: N818 (a refusal in words, not a failure)
    """Make one can't start; the message says why, in words the owner can read."""


def make_request(idea: str, rows: list[dict[str, Any]]) -> ConsoleRequest:
    """The scratch frame for `skill-creator`, bound to the catalog's copy of it.

    Args:
        idea: What the owner wants the skill to do (already length-checked).
        rows: The catalog rows (skills/catalog); `skill-creator` must be among them.

    Returns:
        A ConsoleRequest showing "Make a skill: <idea>" and sending the frame.

    Raises:
        MakeRefused: `skill-creator` isn't installed (or its name is invalid).
        RequestError: The frame is longer than a chat message may be.
    """
    creator = next((r for r in rows if r.get("name") == SKILL_CREATOR and r.get("valid")), None)
    if creator is None:
        raise MakeRefused(NOT_INSTALLED)
    framed = framed_request(SKILL_CREATOR, idea, creator["path"], creator["unique"])
    return dataclasses.replace(
        framed,
        display_text=f"Make a skill: {idea}",
        orchestrator_text=f"{framed.orchestrator_text}\n{SCRATCH_LINE}",
    )
