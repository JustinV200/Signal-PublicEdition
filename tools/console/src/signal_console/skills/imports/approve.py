"""Approve: install exactly the reviewed snapshot, only after Allow in the desktop dialog (D9).

The page's Approve button only asks for the dialog. Before it shows, the
quarantine is read and hashed again: a hash that isn't the reviewed one (or the
one the page saw) brings the review back instead. The name is checked again
against the agent's commands (refused while the daemon can't answer) and the
installed skills, and SKILL.md's frontmatter and what the files would load as
(refuse_more_than_a_skill) as the import did. The dialog
(packages/confirm: Deny focused, Allow armed after a delay) names the skill, its
source, its file count and the snapshot hash.
Only Allow installs, from the bytes hashed before the dialog, so a change made
while it was open never lands. Deny, a timeout or a closed dialog installs nothing.

Nothing unfinished ever lies in the skills folder, where Claude Code would load it as a
skill: the copy being written and the copy being replaced both live beside it, in
`~/.claude/signal-skill-work/<hex>/`, which goes once it is empty.
"""

from __future__ import annotations

import asyncio
import contextlib
import secrets
from pathlib import Path
from typing import TYPE_CHECKING, Any

from signal_confirm import sanitize_text

from signal_console.skills.catalog import loose_name_reason
from signal_console.skills.imports.commands import refuse_taken_name
from signal_console.skills.imports.limits import ChangedSinceReview, ImportRefused
from signal_console.skills.imports.pending import discard_tree
from signal_console.skills.imports.review import open_review
from signal_console.skills.imports.snapshot import Snapshot, refuse_unmovable, write_tree
from signal_console.skills.imports.sources import refuse_more_than_a_skill, skill_text
from signal_console.skills.imports.words import os_error_words

if TYPE_CHECKING:
    from signal_console.skills.imports import ImportContext

DIALOG_TITLE = "Install a skill?"
MAX_SOURCE_CHARS = 200
NOT_INSTALLED = "Not installed: the dialog was denied, closed or timed out."
# Beside the skills folder: the same drive, so renames work, and nothing loads skills from it.
WORK_DIR = "signal-skill-work"
# Where a leftover is, for the owner. No full path: no refusal carries one.
_WHERE = f"in {WORK_DIR}, in your .claude folder"
_LINKED = (
    f"Your skills folder, this skill's folder in it, or {WORK_DIR} beside it is a link, "
    "so nothing was installed."
)
# One Approve at a time, so two dialogs never race to install the same name.
_APPROVE_LOCK = asyncio.Lock()


async def approve(context: ImportContext, name: str, digest: str) -> dict[str, Any]:
    """Install the waiting import `name` if the owner allows it in the desktop dialog.

    Args:
        context: Where things live (skills/imports.ImportContext).
        name: The waiting import.
        digest: The snapshot hash the page's review showed.

    Returns:
        `{installed: true, name}`, with `note` when a work folder couldn't be fully deleted,
        or `{installed: false, reason}` when the dialog didn't end in Allow (the import
        stays waiting).

    Raises:
        ChangedSinceReview: The files don't hash to the reviewed snapshot (carries a new review).
        ImportRefused: Nothing waiting, a frontmatter that isn't plain, a command's name or the
            daemon can't say, a name clash, more than a skill (a plugin or `.claude` folder,
            a reserved name, another `name:`), or an install folder inside the repo.
    """
    async with _APPROVE_LOCK:
        record, snapshot = await asyncio.to_thread(context.pending.read, name)
        if not digest or snapshot.digest != record.reviewed_digest or digest != snapshot.digest:
            raise ChangedSinceReview(await open_review(context, name))
        # The quarantine could hold a SKILL.md the import's check would have refused.
        loose = loose_name_reason(skill_text(snapshot))
        if loose:
            raise ImportRefused(loose)
        refuse_more_than_a_skill(name, snapshot)
        target = context.user_skills / name
        rows = await asyncio.to_thread(context.catalog_rows)
        await refuse_taken_name(name, context.commands, rows, target)
        _refuse_inside_repo(target, context.repo_root)
        message = _dialog_message(name, record.source, snapshot, replaces=target.exists())
        if not await context.confirm(DIALOG_TITLE, message):
            return {"installed": False, "reason": NOT_INSTALLED}
        leftover = await asyncio.to_thread(install, snapshot, target)
        # The skill is installed by now, so a failed clean-up mustn't answer "Not
        # installed"; the leftover stays under Not approved. The digest keeps an import
        # that landed while the dialog was open.
        with contextlib.suppress(ImportRefused, OSError):
            await asyncio.to_thread(context.pending.remove, name, digest)
        result = {"installed": True, "name": name}
        if leftover:
            result["note"] = (
                f"A work folder couldn't be fully deleted. Delete the folder {leftover} {_WHERE}."
            )
        return result


def install(snapshot: Snapshot, target: Path) -> str | None:
    """Write the snapshot to `target`, swapping out any copy already there.

    The files are written to a work folder first, so a failed write never leaves half a
    skill installed; on a failure the old copy is put back.

    Returns:
        The work folder's name when it couldn't be fully deleted, else None.

    Raises:
        ImportRefused: The skills folder, the target or the work folder is a link (it could
            point anywhere), the old copy's paths are too long to move aside, the files
            can't be stored exactly (see write_tree), or a failure left something behind
            (the words say where).
        OSError: The files couldn't be written. The old copy is as it was.
    """
    skills = target.parent
    skills.mkdir(parents=True, exist_ok=True)
    work_root = skills.parent / WORK_DIR
    if _is_link(skills) or _is_link(target) or _is_link(work_root):
        raise ImportRefused(_LINKED)
    work = work_root / secrets.token_hex(8)
    new, old = work / "new", work / "old"  # names of one length: what fits one fits both
    if target.is_dir():
        refuse_unmovable(target, old)  # a copy placed by hand may hold longer paths
    try:
        write_tree(snapshot, new, target)
        # shortcut: a console killed between these two renames leaves the name missing and
        # the old copy in the work folder. The next import of the name works; nothing
        # restores or sweeps the old one.
        if target.exists():
            target.rename(old)
        new.rename(target)
    except (OSError, ImportRefused) as error:
        _undo(work, target, error)
        raise
    return None if _clear(work) else work.name


def _undo(work: Path, target: Path, error: OSError | ImportRefused) -> None:
    """Put the old copy back and delete the work folder after a failed install.

    Raises:
        ImportRefused: Either couldn't be done; the words say what is left and where.
    """
    why = f"{os_error_words(error)}." if isinstance(error, OSError) else str(error)
    old = work / "old"
    if old.exists():
        try:
            old.rename(target)
        except OSError:
            discard_tree(work / "new")  # only the new copy: the old one must stay
            raise ImportRefused(
                f"Not installed: {why} Your old copy couldn't be put back: it is the folder "
                f"{work.name}\\old {_WHERE}. Move it into your skills folder as {target.name}."
            ) from error
    if not _clear(work):
        raise ImportRefused(
            f"Not installed: {why} A work folder couldn't be deleted: {work.name} {_WHERE}."
        ) from error


def _clear(work: Path) -> bool:
    """Delete a work folder, and their parent once empty; False when something is left."""
    if work.exists() and not discard_tree(work):
        return False
    with contextlib.suppress(OSError):  # not empty (an earlier leftover), or never made
        work.parent.rmdir()
    return True


def _refuse_inside_repo(target: Path, repo_root: Path) -> None:
    """Refuse an install folder that resolves inside the repo (its skills are never written)."""
    if target.resolve().is_relative_to(repo_root.resolve()):
        raise ImportRefused("Skills install only into your own skills folder, never the repo.")


def _dialog_message(name: str, source: str, snapshot: Snapshot, *, replaces: bool) -> str:
    """The dialog's lines: the skill, its source, file count and snapshot hash."""
    lines = [
        f"Install the skill '{name}' into your own skills folder?",
        f"Source: {sanitize_text(source, MAX_SOURCE_CHARS)}",
        f"Files: {len(snapshot.files)}",
        f"Snapshot hash: {snapshot.digest}",
    ]
    if replaces:
        lines.append(f"This replaces your installed skill '{name}'.")
    return "\n".join(lines)


def _is_link(path: Path) -> bool:
    """A symlink or a Windows junction."""
    return path.is_symlink() or path.is_junction()
