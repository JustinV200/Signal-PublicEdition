"""Signal's own Codex home, so the owner's `~/.codex` is never read.

One home for all Codex agents. It is cleaned before every launch and clear: a rule file
left there would take the asks away (measured), and the next thread reads it.
"""

import contextlib
import os
import shutil
import tempfile
from pathlib import Path

HOME_DIR_NAME = "codex"
# Every rule of an agent goes in the thread parameters: a half-written config counts for
# nothing, without an error.
CONFIG_TEXT = 'cli_auth_credentials_store = "file"\n'
_PLANTED = ("rules", "AGENTS.md", "AGENTS.override.md", "hooks.json", "prompts", ".env")


def codex_home(state_dir: Path) -> Path:
    """`<state>/codex`, absolute."""
    return state_dir.resolve() / HOME_DIR_NAME


def clean_home(home: Path) -> None:
    """Make the home (0700), put the config in place and remove what Codex would obey.

    `auth.json` and `sessions/` are never touched.

    Raises:
        OSError: The home can't be made safe.
    """
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    home.chmod(0o700)
    _write_config(home / "config.toml")
    for name in _PLANTED:
        path = home / name
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink(missing_ok=True)


def _write_config(path: Path) -> None:
    """Replace the file whole, and only when it differs."""
    with contextlib.suppress(OSError, UnicodeError):
        if not path.is_symlink() and path.read_text(encoding="utf-8") == CONFIG_TEXT:
            return
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix="config-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as file:
            file.write(CONFIG_TEXT)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)
