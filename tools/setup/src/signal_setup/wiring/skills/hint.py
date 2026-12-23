"""What `setup status` says about a tool's skills, read-only."""

from pathlib import Path

from signal_setup import registry
from signal_setup.registry import Tool
from signal_setup.wiring import ledger
from signal_setup.wiring.skills.files import SkillFilesError, tree_digest


def skill_hint(root: Path, tool: Tool, skills_dir: Path) -> str | None:
    """What `setup status` says about a done tool's skills, or None.

    `skill <name> not installed: run setup wire` (setup's copy is gone), `skill <name> out
    of date: run setup wire` (the copy is setup's unchanged one but the tool's source
    differs) or `skill <name> can't be read: <error>`. None means no skills, or each one
    installed and current. A skill the user made or changed gives no hint: it is theirs.
    """
    recorded = ledger.load(root).skills
    hints = [h for name in tool.skills if (h := _one(root, tool.id, name, skills_dir, recorded))]
    return "; ".join(hints) or None


def _one(
    root: Path, tool_id: str, name: str, skills_dir: Path, recorded: dict[str, str]
) -> str | None:
    """The hint for one skill, or None."""
    target = skills_dir / name
    if not target.exists():
        return f"skill {name} not installed: run setup wire"
    if name not in recorded:
        return None  # the user's own skill of that name
    try:
        installed = tree_digest(target)
        fresh = tree_digest(root / registry.skill_source(tool_id, name))
    except (OSError, SkillFilesError) as error:
        return f"skill {name} can't be read: {error}"
    if installed == recorded[name] and fresh != installed:
        return f"skill {name} out of date: run setup wire"
    return None
