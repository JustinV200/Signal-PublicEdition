"""One restore: pick the snapshot, extract into a new folder and, with `--in-place`, add what
the live folders lack. No existing file is changed or deleted.
"""

import logging
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from signal_backup.config import load_settings
from signal_backup.engine import Restic
from signal_backup.errors import RestoreRefused
from signal_backup.parts import REENTER, Part, find_parts, pc_id
from signal_backup.paths import BackupPaths
from signal_backup.private import make_private_dir
from signal_backup.restore import rooms
from signal_backup.restore.choose import Chosen, choose, select_parts
from signal_backup.restore.extract import extract
from signal_backup.restore.inplace import put_back
from signal_backup.restore.preview import preview
from signal_backup.restore.running import refuse_if_tools_run
from signal_backup.restore.selection import Selection, clean_path, folder_name
from signal_backup.restore.source import open_source
from signal_backup.run import local_now, logged, try_lock

_log = logging.getLogger(__name__)
_LOOK_FIRST = (
    "Before you start anything: tools may not know what they did since {time}. Look at the "
    "scheduler, trading-desk, jobhunt and rcs first."
)
_GIT_WORDS = (
    "Unpushed work is in git/: clone the remote, then "
    '`git fetch <full path to name.bundle> "refs/*:refs/restored/*"`. If there\'s no remote, or it '
    "was a folder on the lost PC, run `git init <new folder>` and fetch there. Changed files are "
    "in git/<name>/worktrees."
)
Say = Callable[[str], None]


@dataclass(frozen=True)
class Options:
    """What was asked for on the command line."""

    snapshot: str | None = None
    parts: tuple[str, ...] = ()
    path: str | None = None
    in_place: bool = False
    from_target: bool = False
    pc: str | None = None
    key_file: str | None = None
    dry_run: bool = False


def run_restore(paths: BackupPaths, options: Options, say: Say = print) -> int:
    """Restore, or with `dry_run` only say what would happen.

    Returns:
        0, or 1 if some file couldn't be added.

    Raises:
        BackupError: It was refused or failed; in place, nothing was changed or deleted.
    """
    path = clean_path(options.path)
    if not paths.state_dir.is_dir():
        make_private_dir(paths.state_dir)
    with logged(paths), try_lock(paths.lock_file) as is_mine:
        if not is_mine:
            raise RestoreRefused("a backup or restore is running; try again when it's done")
        if options.in_place and not options.dry_run:
            refuse_if_tools_run(paths.repo_root)
        with open_source(
            paths,
            from_target=options.from_target,
            pc=options.pc,
            key_file=options.key_file,
            keep=options.dry_run,
            say=say,
        ) as restic:
            return _restore(paths, options, restic, path, say)


def _restore(paths: BackupPaths, options: Options, restic: Restic, path: str, say: Say) -> int:
    chosen = choose(restic, options.snapshot)
    for note in chosen.notes:
        say(note)
    policy, rooms_words = _rooms_policy(paths, chosen, options.in_place)
    parts = select_parts(chosen.manifest, options.parts, options.in_place)
    listing = {entry.path: entry for entry in restic.ls(chosen.snapshot.id)}
    selection = Selection(chosen, listing, parts, path, policy)
    live = _live_parts(paths) if options.in_place else None
    if options.dry_run:
        for line in [*preview(selection, live), rooms_words.format(folder="a side folder")]:
            say(line)
        return 0
    out = _new_folder(paths, restic.restore_size(chosen.snapshot.id), options.in_place)
    for note in extract(restic, selection, out):
        say(note)
    code = 0
    if live is None:
        say(f"Restored into {out}. It holds plain keys and tokens: delete it when you're done.")
        if selection.repos:
            say(_GIT_WORDS)
    else:
        code = _put_back(paths, selection, live, out, say)
    say(rooms_words.format(folder=out))
    say("To enter again: " + "; ".join(f"{e.tool}: {e.what}" for e in REENTER))
    _log.info("restored %s, in place: %s", chosen.snapshot.id[:8], options.in_place)
    return code


def _rooms_policy(paths: BackupPaths, chosen: Chosen, in_place: bool) -> tuple[str, str]:
    """What the rooms rules drop for this restore, and what to say about it."""
    is_same_pc = chosen.manifest["pc_id"] == pc_id(paths.home)
    if not in_place:
        if is_same_pc:
            return rooms.SAME_PC_FOLDER, rooms.NO_KEYS_WORDS
        return rooms.OTHER_PC_FOLDER, rooms.OTHER_PC_WORDS
    if not is_same_pc:
        return rooms.NO_ROOMS, rooms.OTHER_PC_WORDS
    moved_here = (rooms.state_dir(paths.repo_root) / "identity.moved.json").exists()
    if moved_here or chosen.rooms_moved:
        return rooms.NO_ROOMS, rooms.MOVED_WORDS
    return rooms.IN_PLACE, rooms.NOT_PUT_BACK_WORDS


def _live_parts(paths: BackupPaths) -> dict[str, Part]:
    return {part.id: part for part in find_parts(paths, load_settings(paths))}


def _new_folder(paths: BackupPaths, size: int, in_place: bool) -> Path:
    needed = size * (2 if in_place else 1)
    free = shutil.disk_usage(paths.state_dir).free
    if free < needed:
        raise RestoreRefused(
            f"not enough free space: {free / 1e9:.1f} GB free, {needed / 1e9:.1f} GB needed"
        )
    make_private_dir(paths.restored_dir)
    stamp = local_now().strftime("%Y%m%d-%H%M%S")
    number, out = 1, paths.restored_dir / stamp
    while out.exists():
        number += 1
        out = paths.restored_dir / f"{stamp}-{number}"
    out.mkdir()
    return out


def _put_back(
    paths: BackupPaths, selection: Selection, live: dict[str, Part], out: Path, say: Say
) -> int:
    folders = {part["id"]: folder_name(part["id"]) for part in selection.trees}
    databases = {(d["part"], d["rel"]) for d in selection.chosen.manifest["databases"]}
    refuse_if_tools_run(paths.repo_root)  # again, right before the first write
    counts = put_back(out, live, folders, databases)
    for line in [*counts.notes, *(f"not added: {text}" for text in counts.failed)]:
        say(line)
    say(f"Added {counts.added} files; {counts.there} already there; {counts.left_out} left out.")
    say(f"The extracted copy is in {out}. It holds plain secrets: delete it when you're done.")
    say(_LOOK_FIRST.format(time=selection.chosen.manifest["made_at"]))
    return 1 if counts.failed else 0
