"""The whole placing, in its order: files, other repositories, Signal's own, worktrees' files.

Signal's git step rewrites fleet's own source, so every module used here is imported at the top.
"""

import hashlib
import os
from pathlib import Path

from signal_fleet.move import Note
from signal_fleet.paths import FleetPaths
from signal_fleet.payload import Staging, native
from signal_fleet.place.files import place_files
from signal_fleet.place.prepared import load_prepared
from signal_fleet.place.repos import place_repo


def place_all(staging: Staging, paths: FleetPaths, old: str = "the old PC") -> tuple[Note, ...]:
    """Place what `prepare` planned and return every checklist line it gives. Repeatable.

    Raises:
        FleetError: a file stayed held open, or a repository couldn't be made.
        OSError: the disk is full.
    """
    prepared = load_prepared(staging)
    lines = place_files(staging, prepared, paths)
    replaced = paths.replaced(staging.migration)
    # Signal's checkout last.
    for plan in sorted(prepared.repos, key=lambda plan: plan.repo.part == "signal"):
        bundle = staging.bundle(plan.bundle)
        target = Path(plan.target)
        lines += place_repo(
            plan.repo, target, staging.migration, bundle=bundle, replaced=replaced, old=old
        )
    lines += place_files(staging, prepared, paths, worktrees=True)
    notes = list(prepared.named)
    notes += [Note(f"placed:{_short(words)}", words, None) for words in lines]
    for file, key, path in prepared.checks:
        if not os.path.exists(native(path)):
            words = f"{file}: the path in {key} isn't on this PC"
            notes.append(Note(f"missing:{file}:{key}", words, None))
    # Counted from the folder, so a run that was cut off and run again still says it.
    kept = sum(len(files) for _, _, files in os.walk(native(replaced)))
    if kept:
        count = "1 file" if kept == 1 else f"{kept} files"
        words = f"{count} of this PC's own were replaced; the copies are in {replaced}"
        if kept == 1:
            words = words.replace("were replaced; the copies are", "was replaced; its copy is")
        notes.append(Note("replaced", words, None))
    return tuple(notes)


def _short(words: str) -> str:
    return hashlib.sha256(words.encode("utf-8", "surrogatepass")).hexdigest()[:12]
