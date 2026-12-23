"""What a re-import changes against the installed copy, for the review (spec 7.5a).

Text files get a unified diff. A file with a binary copy on either side has no diff,
only a note saying which, and so does a file past the review's line budget. A diff is
split into lines on "\\n" only, as the page draws it, and says when a last line has none.
"""

import difflib
from typing import Any

from signal_console.skills.imports.snapshot import SkillFile, Snapshot

BINARY_NOTE = "binary, not shown"
# difflib's time grows far faster than the text, and many short files are as slow as one long
# one, so one review compares at most this many lines in all.
MAX_DIFF_LINES = 2000
TOO_LONG_NOTE = "too long to compare, whole file shown"
# A new copy that is binary is listed as one by the review; otherwise its text is shown.
OLD_BINARY_NOTE = "the installed copy is binary, whole file shown"
NEW_BINARY_NOTE = "the new copy is binary, not shown"


def diff_snapshots(installed: Snapshot, incoming: Snapshot) -> dict[str, Any]:
    """`{added, removed, changed: [{path, diff, note?}]}` from the installed copy to the import.

    `note` is there only for a file that isn't compared (a binary copy, or over the
    review's line budget), with `diff` "".

    Args:
        installed: The skill as it is installed now.
        incoming: The import waiting for approval.
    """
    old = {file.path: file for file in installed.files}
    new = {file.path: file for file in incoming.files}
    return {
        "added": sorted(new.keys() - old.keys()),
        "removed": sorted(old.keys() - new.keys()),
        "changed": _changed_rows(old, new),
    }


def _changed_rows(old: dict[str, SkillFile], new: dict[str, SkillFile]) -> list[dict[str, str]]:
    """One row per file in both copies with other bytes, in path order.

    A text file costs the line count of its longer side. One that no longer fits gets a
    note instead of a diff and costs nothing, so a smaller file after it is still compared.
    """
    rows = []
    lines_left = MAX_DIFF_LINES
    for path in sorted(old.keys() & new.keys()):
        before, after = old[path], new[path]
        if before.sha256 == after.sha256:
            continue
        if before.is_binary or after.is_binary:
            note = NEW_BINARY_NOTE if after.is_binary else OLD_BINARY_NOTE
            rows.append({"path": path, "diff": "", "note": note})
            continue
        cost = max(len((side.text or "").splitlines()) for side in (before, after))
        if cost > lines_left:
            rows.append({"path": path, "diff": "", "note": TOO_LONG_NOTE})
            continue
        lines_left -= cost
        rows.append({"path": path, "diff": _file_diff(before, after)})
    return rows


def _lines(text: str) -> list[str]:
    """The text's lines for a diff, each ending in "\\n".

    A last line without one gets the missing newline said in words; left bare, the next
    removed or added line would be drawn on the end of it.
    """
    *lines, last = text.split("\n")
    ended = [f"{line}\n" for line in lines]
    return [*ended, f"{last}\n\\ No newline at end of file\n"] if last else ended


def _file_diff(before: SkillFile, after: SkillFile) -> str:
    """A unified diff of one text file."""
    lines = difflib.unified_diff(
        _lines(before.text or ""),
        _lines(after.text or ""),
        # No path: the row names the file, and a line break in one could add a fake line.
        fromfile="installed",
        tofile="import",
    )
    return "".join(lines)
