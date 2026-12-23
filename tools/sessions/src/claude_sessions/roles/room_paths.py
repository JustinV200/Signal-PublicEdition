"""Room folder confinement: a room agent's file tools stay inside its room's folder (spec 7.8).

Applies in every mode, so text from another member can't make the agent read (or write)
outside the folder and post it back. It reads any tool's own path arguments (file_path,
notebook_path, path, and a Glob's pattern), so a tool added later is checked too. A shell
command, if the room picked Shell, can't be confined this way.

The folder's `log/` is refused too, for reading and writing: it holds the room's signed log
and the agent threads cleared away.
"""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

# The input keys that hold paths, for whichever tool carries them.
PATH_KEYS = ("file_path", "notebook_path", "path")
# Glob's pattern is a path too.
PATTERN_TOOL = "Glob"
PARENT_PART = ".."
LOG_FOLDER = "log"


def is_inside_folder(tool_name: str, tool_input: Mapping[str, Any], folder: str) -> bool:
    """Whether the tool call touches only files inside folder.

    Args:
        tool_name: The tool, e.g. "Read".
        tool_input: Its input as the agent sent it.
        folder: The room folder.

    Returns:
        True for a call without paths, or when every path resolves inside folder. A missing
        key means the cwd (the folder) and is fine. A non-text value is False.
    """
    root = Path(folder).resolve()
    keys = (*PATH_KEYS, "pattern") if tool_name == PATTERN_TOOL else PATH_KEYS
    for key in keys:
        if key not in tool_input:
            continue
        value = tool_input[key]
        if not isinstance(value, str) or not _is_inside(value, root, is_pattern=key == "pattern"):
            return False
    return True


def _is_inside(value: str, root: Path, is_pattern: bool) -> bool:
    """Whether one path (or glob pattern) value resolves inside root."""
    # The CLI expands "~", "~/x" and "~\x" to the home folder, which a plain join would miss
    # (and POSIX expanduser skips "~\x"), so refuse any "~" start and expand the rest.
    if value.startswith("~"):
        return False
    path = Path(os.path.expanduser(value))
    # A glob pattern may climb out with "..", even behind a wildcard.
    if is_pattern and PARENT_PART in path.parts:
        return False
    candidate = path if path.is_absolute() else root / path
    resolved = candidate.resolve()
    if not resolved.is_relative_to(root):
        return False
    # Both ways round: what was named, and where links lead.
    return not (_is_in_log(Path(os.path.normpath(candidate)), root) or _is_in_log(resolved, root))


def _is_in_log(path: Path, root: Path) -> bool:
    """Whether path is the root's log folder or in it, however Windows lets it be spelled."""
    if not path.is_relative_to(root):
        return False
    parts = path.relative_to(root).parts
    # "LOG", "log." and "log::$INDEX_ALLOCATION" all open the same folder.
    return bool(parts) and parts[0].split(":")[0].rstrip(". ").casefold() == LOG_FOLDER
