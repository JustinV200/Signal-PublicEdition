"""`--dry-run`: per part, what a restore would write, what is there and what is left out."""

import os
from pathlib import Path

from signal_backup.parts import Part
from signal_backup.restore import rooms
from signal_backup.restore.inplace import is_runtime
from signal_backup.restore.selection import Selection, is_under, join


def preview(selection: Selection, live: dict[str, Part] | None) -> list[str]:
    """One line per part.

    Args:
        live: This PC's parts by id for an in-place restore; None for one to a folder.
    """
    lines = [_part_line(selection, part, live) for part in selection.trees]
    for part in selection.repos:
        name = part["id"].removeprefix("git:")
        records = [
            entry
            for path, entry in selection.listing.items()
            if path
            in (
                f"{selection.chosen.staging}/git/{name}.bundle",
                f"{selection.chosen.staging}/git/{name}.json",
            )
        ]
        size = sum(entry.size for entry in records)
        lines.append(f"{part['id']}: bundle and record, {size / 1e6:.1f} MB, and changed files")
    return lines


def _files(selection: Selection, part: dict) -> dict[str, int]:
    """{path within the part: bytes} of the part's files in the snapshot, staged copies too."""
    base = part["snapshot_path"]
    wanted = join(base, selection.path)
    found = {}
    for path, entry in selection.listing.items():
        if entry.type == "file" and is_under(path, wanted):
            rel = "" if part["kind"] == "file" else path[len(base) + 1 :]
            found[rel] = entry.size
    for rel, copy in selection.databases(part):
        found["" if part["kind"] == "file" else rel] = selection.listing[copy].size
    return found


def _part_line(selection: Selection, part: dict, live: dict[str, Part] | None) -> str:
    write = size = there = left_out = 0
    if live is not None and part["id"] not in live:
        return f"{part['id']}: this PC has no such part"
    for rel, bytes_ in _files(selection, part).items():
        target = _target(live[part["id"]], rel) if live is not None else None
        stays_out = target and (is_runtime(target.as_posix()) or rooms.is_unit(part["id"], rel))
        if selection.is_dropped(part, rel) or stays_out:
            left_out += 1
        elif target and os.path.lexists(target):
            there += 1
        else:
            write += 1
            size += bytes_
    already = f"; {there} already there" if live is not None else ""
    return (
        f"{part['id']}: {write} files, {size / 1e6:.1f} MB to write{already}; {left_out} left out"
    )


def _target(part: Part, rel: str) -> Path:
    return part.path / rel if rel else part.path
