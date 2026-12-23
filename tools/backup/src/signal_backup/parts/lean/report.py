"""What the last run left out, in words: the reader of `.state/left-out.json`.

The file maps a key to [bytes, files], or to a word when there's no number. A key is a reason,
`yours:<path>` for one `[sources] exclude` entry, or `ignored:<part id>`.
"""

import json
from pathlib import Path

# id: (what it is, how it comes back)
REASONS = {
    "chats": (
        "old chats, agents' chats, saved tool outputs",
        "it doesn't; handoffs, memory, commits and life/ hold the results",
    ),
    "evidence": (
        "pictures, video, arrays and programs under .scratch/",
        "rerun the test or the simulation",
    ),
    "worktrees": (
        "unchanged and ignored files in worktree copies",
        "`git worktree add` into a new folder, then copy the saved files over it",
    ),
    "screens": ("browser screenshots, whiteboard camera pictures", "made as you go"),
    "downloads": (
        "installers downloaded by the browser",
        "download again; copy one worth keeping into life/",
    ),
    "logs": ("*.log in tool state and in tools/*/.logs/", "made as you go"),
    "rebuilt": ("caches, virtualenvs, profiles and the like", "made again by programs or sign-in"),
    "git": (".git folders (unpushed commits are bundled)", "clone, then fetch the bundle"),
}
_YOURS = "your [sources] exclude: it stays on this PC only"
_IGNORED = "made again by the project; add a folder to extra_paths to save it"
UNKNOWN_LINE = "Left out: known after the first run"
_MEGABYTE = 1_000_000


def left_out_lines(file: Path) -> list[str]:
    """The list, largest first, for `status` and `sources`. A file that isn't there, or that
    can't be read, says it isn't known.
    """
    try:
        found = json.loads(file.read_text(encoding="utf-8"))
        ordered = sorted(found.items(), key=lambda item: (-_bytes(item[1]), item[0]))
        lines = [_line(key, value) for key, value in ordered]
    except (OSError, ValueError, AttributeError, TypeError, LookupError):
        return [UNKNOWN_LINE]
    return ["Left out at the last run:", *lines]


def _bytes(value: list[int] | str) -> int:
    return -1 if isinstance(value, str) else value[0]


def _line(key: str, value: list[int] | str) -> str:
    reason, _, name = key.partition(":")
    if reason == "yours":
        what, back = name, _YOURS
    elif reason == "ignored":
        what, back = f"git-ignored files in git:{name.removeprefix('git:')}", _IGNORED
    else:
        what, back = REASONS[reason]
    if isinstance(value, str):
        size = value
    else:
        size = f"{value[0] / _MEGABYTE:,.1f} MB" if value[0] >= _MEGABYTE / 10 else "under 0.1 MB"
    return f"  {size:>14}  {what} (comes back: {back})"
