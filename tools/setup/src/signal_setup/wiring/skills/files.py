"""File work for tool skills: hash a skill folder, copy it in, take it out.

Setup writes into and deletes from the user's ~/.claude/skills, so every function here
refuses a link (a symlink or a Windows junction) rather than follow it: a link could point
anywhere. The same few lines live in the console's skill installer; each tool stays
standalone, so setup keeps its own.
"""

import hashlib
import secrets
import shutil
from pathlib import Path


class SkillFilesError(ValueError):
    """A skill folder holds a link or isn't a folder (the words say which)."""


def is_link(path: Path) -> bool:
    """A symlink or a Windows junction."""
    return path.is_symlink() or path.is_junction()


def tree_digest(folder: Path) -> str:
    """The sha256 over every file in `folder`: sorted relative posix path, NUL, bytes, NUL.

    Raises:
        SkillFilesError: `folder` isn't a folder, or it or anything in it is a link.
        OSError: A file couldn't be read.
    """
    if is_link(folder):
        raise SkillFilesError(f"{folder} is a link")
    if not folder.is_dir():
        raise SkillFilesError(f"{folder} isn't a folder")
    entries = sorted(folder.rglob("*"), key=lambda p: p.relative_to(folder).as_posix())
    digest = hashlib.sha256()
    for path in entries:
        if is_link(path):
            raise SkillFilesError(f"{path} is a link")
        if path.is_file():
            digest.update(path.relative_to(folder).as_posix().encode("utf-8") + b"\0")
            digest.update(path.read_bytes() + b"\0")
    return digest.hexdigest()


def copy_tree(source: Path, target: Path) -> None:
    """Copy `source` to `target`, swapping out any copy already there.

    Writes beside `target` first and renames it in, so a failure leaves the old copy (and no
    hidden folder, which Claude Code could load as a skill). The caller has already
    checked `source` for links (tree_digest). Raises OSError.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    work = target.parent / f".signal-setup-{secrets.token_hex(8)}"
    old = target.parent / f".signal-replaced-{secrets.token_hex(8)}"
    try:
        shutil.copytree(source, work)
        if target.exists():
            target.rename(old)
        work.rename(target)
    except OSError:
        if old.exists() and not target.exists():
            old.rename(target)
        shutil.rmtree(work, ignore_errors=True)
        raise
    shutil.rmtree(old, ignore_errors=True)


def remove_tree(path: Path) -> None:
    """Delete the folder at `path`. Raises SkillFilesError for a link, OSError on a failure."""
    if is_link(path):
        raise SkillFilesError(f"{path} is a link")
    shutil.rmtree(path)
