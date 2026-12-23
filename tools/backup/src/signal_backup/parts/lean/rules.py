"""The lean exclude lines, in the order restic is to read them.

They never enter `Part.exclude`, which fleet reads: a move to another PC takes everything.
"""

from datetime import datetime
from pathlib import Path

from signal_backup.parts.lean.chats import chat_patterns
from signal_backup.parts.model import Part
from signal_backup.parts.rules import escaped, is_literal

# Relative to the Signal checkout, by reason.
_SIGNAL = {
    "screens": ("tools/browser/.screenshots", "tools/whiteboard/.state/snapshots"),
    "downloads": ("tools/browser/.downloads/*.exe", "tools/browser/.downloads/*.msi"),
    "logs": (
        "tools/*/.logs/*.log",
        "tools/*/.state/*.log",
        "tools/*/.state/*.log.*",
        "tools/*/.state/*/*.log",
        "tools/*/.state/*/*.log.*",
    ),
}
# Relative to `.claude`.
_CLAUDE = ("projects/*/*/subagents", "projects/*/*/tool-results")
# Endings of test evidence: left out anywhere below a `.scratch`. Not archives, which may hold
# the only copy of something.
_EVIDENCE = (
    *("png", "jpg", "jpeg", "webp", "gif", "bmp", "mp4", "webm", "mov", "avi", "mkv"),
    *("npz", "npy", "pkl", "nbc", "nbi", "whl", "exe", "dll", "so", "pyd"),
)


def lean_patterns(
    trees: list[Part],
    checkout: Path,
    days: int,
    now: datetime,
    copies: list[tuple[str, str]],
) -> list[tuple[str, str]]:
    """(line, reason) for the start of the exclude file: the rules of the Signal and `.claude`
    trees, then `copies`, then the `.scratch` rules, then a `!` line for each extra path, which
    so wins over all of them.

    Args:
        trees: The tree and file parts, each at the place it really is.
        checkout: Signal's main checkout, as the chats name it.
        days: See `chat_patterns`.
        copies: The lines for worktree copies.
    """
    found: list[tuple[str, str]] = []
    for tree in trees:
        if not is_literal(tree.path):
            continue
        if tree.id == "signal":
            for reason, patterns in _SIGNAL.items():
                found += [(_below(tree.path, pattern), reason) for pattern in patterns]
        elif tree.id == "claude":
            found += [(_below(tree.path, pattern), "chats") for pattern in _CLAUDE]
            chats = chat_patterns(tree.path / "projects", checkout, days, now)
            found += [(chat, "chats") for chat in chats]
    found += copies
    found += [(f".scratch/**/*.{ending}", "evidence") for ending in _EVIDENCE]
    extras = (escaped(tree.path) for tree in trees if tree.id.startswith("extra:"))
    found += [(f"!{line}", "rebuilt") for line in extras if line is not None]
    return found


def _below(root: Path, pattern: str) -> str:
    return str(root.joinpath(*pattern.split("/")))
