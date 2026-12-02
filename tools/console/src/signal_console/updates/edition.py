"""The edition gate: updates exist only in a public-edition checkout (spec 7.1).

The public checkout commits a repo-root `.signal-edition` file holding `public`;
this private repo never has one, so every update surface stays off here.
"""

from pathlib import Path

EDITION_FILE = ".signal-edition"
PUBLIC_EDITION = "public"


def is_public_edition(repo_root: Path) -> bool:
    """True when `repo_root/.signal-edition` reads `public` (surrounding whitespace ignored)."""
    try:
        return (repo_root / EDITION_FILE).read_text(encoding="utf-8").strip() == PUBLIC_EDITION
    except (OSError, UnicodeDecodeError):
        return False
