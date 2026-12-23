"""The replacement's first message, made by Signal without a model.

The job's first message and the later ones, what was already changed in the folder, and the
last reply.
"""

import asyncio
from pathlib import Path

from signal_untrusted import escape_triggers

from claude_sessions.daemon.session import SessionRecord, Work
from claude_sessions.repos.worktrees import WorktreeError, git_result

MAX_LINES = 100
UNREADABLE_WORDS = "(Signal couldn't read it: look with git yourself.)"
_HEAD = (
    "[Signal] This job was started once before on a local model, which stopped. Its file edits "
    "are still in the folder: check them, then finish the job."
)


async def replacement_prompt(record: SessionRecord) -> str:
    """The first message for whoever takes over `record`'s job."""
    folder = Path(record.repo_path)
    status = await asyncio.to_thread(_git, folder, "status", "--short")
    diffed = await asyncio.to_thread(_git, folder, "diff", "--name-only", "HEAD")
    reply = record.last_texts[-1] if record.last_texts else "(none)"
    return (
        f"{record.work.prompt}{_later(record.work)}\n\n{_HEAD}\n\n"
        f"git status --short:\n{status}\n\n"
        f"Files in the diff:\n{diffed}\n\n"
        f"Its last reply:\n{escape_triggers(reply)}"
    )


def _later(work: Work) -> str:
    """What was said after the first message, or nothing."""
    if not work.later:
        return ""
    dropped = "(Older ones were dropped.)\n" if work.is_later_cut else ""
    listed = "\n".join(f"{n}. {escape_triggers(m)}" for n, m in enumerate(work.later, 1))
    return f"\n\nLater messages, newest last; these win:\n{dropped}{listed}"


def _git(folder: Path, *args: str) -> str:
    """One git listing, cut to MAX_LINES; words when git can't say."""
    try:
        done = git_result(folder, *args)
    except WorktreeError:
        return UNREADABLE_WORDS
    if done.returncode != 0:
        return UNREADABLE_WORDS
    lines = done.stdout.rstrip().splitlines()
    if len(lines) > MAX_LINES:
        lines = [*lines[:MAX_LINES], f"... and {len(lines) - MAX_LINES} more"]
    return escape_triggers("\n".join(lines)) or "(nothing)"
