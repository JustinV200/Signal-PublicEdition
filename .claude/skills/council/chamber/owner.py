"""owner.py: the gallery's label in the council chamber, "Citizen <name>".

The owner's name is per machine, so it lives in the repo-root .env (gitignored)
as SIGNAL_OWNER_NAME, the same key the task console reads. show.py looks it up
here and passes the label into the page, which sets it as text only.
"""

from __future__ import annotations

from pathlib import Path

# .claude/skills/council/chamber/owner.py -> the repo root is four folders up.
ENV_PATH = Path(__file__).resolve().parents[4] / ".env"
OWNER_NAME_KEY = "SIGNAL_OWNER_NAME"
CITIZEN = "Citizen"
QUOTE = '"'


def read_owner_name(env_path: Path = ENV_PATH) -> str:
    """The SIGNAL_OWNER_NAME value in `env_path`, or "" when it's missing or empty.

    The first line with the key wins; one pair of surrounding double quotes is
    stripped. Raises OSError if the file exists but can't be read.
    """
    try:
        # utf-8-sig: a .env saved by Windows PowerShell may start with a BOM.
        text = env_path.read_text(encoding="utf-8-sig", errors="replace")
    except FileNotFoundError:
        return ""
    for line in text.splitlines():
        key, has_value, value = line.partition("=")
        if has_value and key.strip() == OWNER_NAME_KEY:
            value = value.strip()
            if len(value) >= 2 and value.startswith(QUOTE) and value.endswith(QUOTE):
                value = value[1:-1].strip()
            return value
    return ""


def citizen_label(env_path: Path = ENV_PATH) -> str:
    """The gallery label: Citizen and the name, or plain Citizen when no name is set."""
    name = read_owner_name(env_path)
    return f"{CITIZEN} {name}" if name else CITIZEN
