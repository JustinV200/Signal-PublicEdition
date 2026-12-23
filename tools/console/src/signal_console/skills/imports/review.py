"""The review of a waiting import: every file in full, hashed as the review opens (spec 7.5a).

Opening the review records the snapshot hash it showed; Approve installs only a
snapshot that still has it. Text files are shown whole; binary files are listed
by name, size and hash as "binary, not shown". A re-import of an installed skill
also carries the diff against the installed copy.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from signal_console.skills.imports.diff import BINARY_NOTE, diff_snapshots
from signal_console.skills.imports.limits import ImportRefused
from signal_console.skills.imports.pending import PendingRecord
from signal_console.skills.imports.snapshot import Snapshot, read_tree
from signal_console.skills.imports.words import os_error_words

if TYPE_CHECKING:
    from signal_console.skills.imports import ImportContext


async def open_review(context: ImportContext, name: str) -> dict[str, Any]:
    """Hash the waiting import, record that hash as reviewed, and return the review.

    Returns:
        `{name, source, digest, fileCount, totalBytes, files, diff}`: each file is
        `{path, size, sha256, binary, text}` (`text` is null and `note` says
        "binary, not shown" for a binary file); `diff` is null unless an installed
        copy exists (see diff.diff_snapshots, or `{error}` when it can't be read).

    Raises:
        ImportRefused: Nothing is waiting under the name, or its files break the rules.
    """
    record, snapshot = await asyncio.to_thread(context.pending.read_for_review, name)
    diff = await asyncio.to_thread(_installed_diff, context, name, snapshot)
    return review_view(record, snapshot, diff)


def review_view(
    record: PendingRecord, snapshot: Snapshot, diff: dict[str, Any] | None
) -> dict[str, Any]:
    """The review's JSON for one snapshot (see open_review)."""
    return {
        "name": record.name,
        "source": record.source,
        "digest": snapshot.digest,
        "fileCount": len(snapshot.files),
        "totalBytes": snapshot.total_bytes,
        "files": [
            {
                "path": file.path,
                "size": len(file.data),
                "sha256": file.sha256,
                "binary": file.is_binary,
                "text": None if file.is_binary else file.text,
                **({"note": BINARY_NOTE} if file.is_binary else {}),
            }
            for file in snapshot.files
        ],
        "diff": diff,
    }


async def list_pending(context: ImportContext) -> list[dict[str, Any]]:
    """Every waiting import's record (name, source, importedAt, reviewedDigest).

    An unreadable one is still listed, with `problem` in words, so it can be discarded.
    """
    return await asyncio.to_thread(_records, context)


async def discard(context: ImportContext, name: str) -> bool:
    """Delete a waiting import; False when there was none.

    Raises:
        ImportRefused: The import's folder is a planted link (see PendingStore.remove).
    """
    return await asyncio.to_thread(context.pending.remove, name)


def _records(context: ImportContext) -> list[dict[str, Any]]:
    rows = []
    for name in context.pending.names():
        try:
            record, _ = context.pending.read(name)
            rows.append(record.as_json())
        except ImportRefused as error:
            rows.append({"name": name, "problem": str(error)})
        except OSError as error:  # a locked file: say so, and still list the others
            problem = f"This import can't be read: {os_error_words(error)}."
            rows.append({"name": name, "problem": problem})
    return rows


def _installed_diff(context: ImportContext, name: str, snapshot: Snapshot) -> dict | None:
    """The diff from the user's installed copy, None when there's none."""
    installed = context.user_skills / name
    if not installed.exists() and not installed.is_symlink():
        return None
    try:
        return diff_snapshots(read_tree(installed), snapshot)
    except ImportRefused as error:
        return {"error": f"The installed copy can't be compared: {error}"}
    except OSError as error:
        return {"error": f"The installed copy can't be compared: {os_error_words(error)}."}
