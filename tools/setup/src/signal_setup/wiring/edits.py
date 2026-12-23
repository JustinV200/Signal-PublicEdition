"""Small file edits setup makes: a .env key and the example .env. Line endings are kept as
they were. Setup writes no value into source code.
"""

import re
import shutil
from pathlib import Path

# A loose address check: one @, no spaces, a dot in the domain. Google checks the rest.
EMAIL_PATTERN = re.compile(r"^[^@\s\"]+@[^@\s\"]+\.[^@\s\"]+$")
# .env values setup writes are single words or ';'-separated paths: nothing that needs quoting.
ENV_VALUE_PATTERN = re.compile(r"^[^\s\"'#=]+$")


def _read(path: Path) -> str:
    """The file's text with its line endings untouched."""
    with path.open(encoding="utf-8", newline="") as f:
        return f.read()


def _write(path: Path, text: str) -> None:
    """Write `text` without translating line endings."""
    with path.open("w", encoding="utf-8", newline="") as f:
        f.write(text)


def ensure_env_file(root: Path) -> Path:
    """Create .env from .env.example if it's missing (.mcp.json's servers load it)."""
    env = root / ".env"
    if not env.exists():
        shutil.copyfile(root / ".env.example", env)
    return env


def set_env_value(root: Path, key: str, value: str) -> None:
    """Set KEY=value in .env, replacing an existing KEY line. Raises ValueError on a bad value."""
    if not ENV_VALUE_PATTERN.match(value):
        raise ValueError("the value can't contain spaces, quotes, '#' or '='")
    env = ensure_env_file(root)
    lines = _read(env).splitlines()
    lines = [ln for ln in lines if not ln.startswith(f"{key}=")] + [f"{key}={value}"]
    _write(env, "\n".join(lines) + "\n")
