"""Conflict copies: the losing version of a path, shown as an ordinary file of its own.

Part of files/conflicts. Nobody posts a copy: every install works it out from the versions it
holds, so all of them get the same name.
"""

import os
from collections.abc import Iterable, Mapping
from dataclasses import replace

from signal_rooms.files.conflicts.rule import Settled, settle
from signal_rooms.files.room_paths import FilePathError, check_rel_path, path_key
from signal_rooms.files.sync_state import SyncRecord
from signal_rooms.files.version import FileVersion
from signal_rooms.identity import fingerprint

_SHORT_FINGERPRINT_CHARS = 9  # `K7Q4-MZ2A`
_MAX_ROUNDS = 10  # a copy of a copy of a copy...: real histories need two or three


def _may_sync(rel: str) -> bool:
    try:
        check_rel_path(rel)
    except FilePathError:
        return False
    return True


def copy_path(version: FileVersion) -> str:
    """`dir/stem (conflict from K7Q4-MZ2A, 1a2b3c4d).ext`, the stem cut until the path is allowed;
    a short name at the room's top when no stem fits."""
    folder, slash, name = version.path.rpartition("/")
    stem, ext = os.path.splitext(name)
    who = fingerprint(bytes.fromhex(version.author))[:_SHORT_FINGERPRINT_CHARS]
    suffix = f" (conflict from {who}, {version.item[:8]}){ext}"
    while stem:
        candidate = f"{folder}{slash}{stem}{suffix}"
        if _may_sync(candidate):
            return candidate
        stem = stem[:-1].rstrip(". ")
    short = f"conflict {version.item[:12]}{ext}"
    return short if _may_sync(short) else f"conflict {version.item[:12]}"


def _as_copy(version: FileVersion) -> FileVersion:
    path = copy_path(version)
    return replace(version, path=path, key=path_key(path), base=())


def with_copies(
    by_key: Mapping[str, list[FileVersion]],
) -> tuple[dict[str, Settled], dict[str, str]]:
    """Every path's result, copies included; and copy key -> key of the file it came from.

    Only real versions get copies. A copy can change its own path's result, so it settles again
    until the copies stop changing, each round from the real versions plus the last copies.
    """
    real_key = {version.item: key for key, group in by_key.items() for version in group}
    copies: dict[str, list[FileVersion]] = {}
    origins: dict[str, str] = {}
    for round_number in range(1, _MAX_ROUNDS + 1):
        settled = {
            key: settle([*by_key.get(key, ()), *copies.get(key, ())])
            for key in sorted({*by_key, *copies})
        }
        found: dict[str, list[FileVersion]] = {}
        sources: dict[str, str] = {}
        for key, result in settled.items():
            for loser in result.losers:
                if real_key[loser.item] == key:  # not a copy itself
                    copy = _as_copy(loser)
                    found.setdefault(copy.key, []).append(copy)
                    sources[copy.key] = key
        if found == copies or round_number == _MAX_ROUNDS:  # `settled` goes with `copies`
            break
        copies, origins = found, sources
    return settled, origins


def is_retired_copy(record: SyncRecord, versions: Iterable[FileVersion]) -> bool:
    """True when the record's path is the copy name of the version it holds."""
    held = path_key(record.path)
    return any(
        version.item == record.version and path_key(copy_path(version)) == held
        for version in versions
    )
