"""Install and remove tool skills in the user's skills folder, as the ledger allows.

A skill is only ever touched when its copy still hashes to what the ledger recorded: a
skill the user made, or a copy they changed, is never overwritten or deleted, and leaves
the ledger (the same rule wiring/merge.py applies to servers and hooks).
"""

from dataclasses import replace
from pathlib import Path

from signal_setup import registry
from signal_setup.wiring.ledger import Ledger
from signal_setup.wiring.plan import Plan
from signal_setup.wiring.skills.files import (
    SkillFilesError,
    copy_tree,
    is_link,
    remove_tree,
    tree_digest,
)


def write_skills(
    root: Path, plan: Plan, added: Ledger, skills_dir: Path
) -> tuple[Ledger, list[str]]:
    """Install the plan's tool skills into `skills_dir` and take out the ones it no longer has.

    Tools found set up by hand (`plan.found`) get no new skill: only one the ledger already
    owns follows its source. Returns the ledger with `skills` as setup owns them now, and
    notes for the user. A failure on one skill becomes a note and leaves that skill's
    record as it was; the others carry on.
    """
    wanted = {name: tool_id for tool_id, name in plan.skills}
    for tool_id, name in plan.found.skills if plan.found else ():
        if name in added.skills:
            wanted.setdefault(name, tool_id)
    if not wanted and not added.skills:
        return added, []
    if is_link(skills_dir):
        return added, [f"{skills_dir} is a link, so setup didn't write there."]
    records, notes = dict(added.skills), []
    for name in sorted({*wanted, *added.skills}):
        if not registry.SKILL_NAME.fullmatch(name):
            records.pop(name, None)  # a ledger edited by hand must not steer a delete
            continue
        try:
            if name in wanted:
                _install_one(root, wanted[name], name, skills_dir, records, notes)
            else:
                _remove_one(name, skills_dir, records, notes)
        except OSError as error:
            notes.append(f"Couldn't update the {name} skill: {error}")
    return replace(added, skills=records), notes


def _install_one(
    root: Path, tool_id: str, name: str, skills_dir: Path, records: dict[str, str], notes: list[str]
) -> None:
    """Install or refresh one wanted skill; `records` and `notes` are updated in place."""
    source, target = registry.skill_source(tool_id, name), skills_dir / name
    try:
        fresh = tree_digest(root / source)
    except SkillFilesError:
        notes.append(
            f"The {name} skill's files ({source.as_posix()}) are missing or hold a link, "
            "so it wasn't installed."
        )
        return
    if is_link(target):
        notes.append(f"{target} is a link, so setup didn't write there.")
        records.pop(name, None)
        return
    if not target.exists():
        copy_tree(root / source, target)
        records[name] = fresh
        return
    recorded = records.get(name)
    if recorded is None:
        notes.append(
            f"Kept your own skill {name} in {skills_dir}; {tool_id}'s copy wasn't installed."
        )
        return
    try:
        installed = tree_digest(target)
    except SkillFilesError:
        notes.append(f"{target} holds a link, so setup didn't write there.")
        records.pop(name, None)
        return
    if installed != recorded:
        notes.append(
            f"Kept your changed copy of the {name} skill; setup no longer updates or removes it."
        )
        records.pop(name)
        return
    if fresh != installed:
        copy_tree(root / source, target)
    records[name] = fresh


def _remove_one(name: str, skills_dir: Path, records: dict[str, str], notes: list[str]) -> None:
    """Take out one skill the plan no longer has, if its copy is still setup's own."""
    target, recorded = skills_dir / name, records.pop(name)
    if is_link(target):
        notes.append(f"{target} is a link, so setup didn't remove it.")
        return
    if not target.exists():
        return
    try:
        is_unchanged = tree_digest(target) == recorded
    except SkillFilesError:
        is_unchanged = False
    if is_unchanged:
        remove_tree(target)
    else:
        notes.append(f"Kept your changed copy of the {name} skill.")
