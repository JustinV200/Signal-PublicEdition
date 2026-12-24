"""What one named manager's settings may hold: the limits and checks reader and writer share.

The sessions daemon reads the same file (tools/sessions `claude_sessions/named/setups.py`), so
a change to a limit or a key belongs in both.
"""

import re

FILE_VERSION = 1
MAX_MANAGERS = 20
MAX_NAME_CHARS = 60
MAX_INSTRUCTIONS_CHARS = 8000
MAX_REPO_CHARS = 1000
# The keys of one stored manager.
KEYS = frozenset({"id", "name", "model", "repo", "instructions"})
ID_PATTERN = re.compile(r"[0-9a-f]{8}")


def name_problem(name: object) -> str | None:
    """Why `name` can't be a manager's stored name, or None when it can."""
    if not isinstance(name, str) or not name.strip():
        return "Give it a name."
    if name != name.strip() or not name.isprintable():
        return "A name is one line of printable text, with no spaces at either end."
    if len(name) > MAX_NAME_CHARS:
        return f"Keep the name to {MAX_NAME_CHARS} characters or fewer."
    return None


def repo_problem(repo: object) -> str | None:
    """Why `repo` can't be a manager's folder (None means Signal's own), or None when it can."""
    if repo is None:
        return None
    if (
        isinstance(repo, str)
        and repo.strip()
        and repo.isprintable()
        and len(repo) <= MAX_REPO_CHARS
    ):
        return None
    return "That folder isn't one Signal can use. Pick it from the list."


def instructions_problem(instructions: object) -> str | None:
    """Why `instructions` can't be stored (they may be empty), or None when they can."""
    if not isinstance(instructions, str):
        return "The instructions have to be text."
    if len(instructions) > MAX_INSTRUCTIONS_CHARS:
        return f"Keep the instructions to {MAX_INSTRUCTIONS_CHARS} characters or fewer."
    # A NUL ends a process argument early, and a lone surrogate can't be written as UTF-8.
    if "\x00" in instructions or any("\ud800" <= char <= "\udfff" for char in instructions):
        return "The instructions hold a character that can't be saved."
    return None
