"""Whether the runner reads alerts aloud: Voice is set up and `[announce] read_aloud` is on.

"Set up" is what setup itself looks for (the audiohub tool's `.venv`, its registry
evidence). A hub that is set up but not running still counts: that run retries later.
"""

import logging
import tomllib
from pathlib import Path

from mail_digest.settings import AUDIOHUB_PROJECT, MODELS_PATH

log = logging.getLogger(__name__)


def read_aloud_on(path: Path = MODELS_PATH) -> bool:
    """`[announce] read_aloud` in mail-digest.toml; True for a missing file, key or bad value."""
    try:
        table = tomllib.loads(path.read_text(encoding="utf-8")).get("announce", {})
    except FileNotFoundError:
        return True
    except (OSError, ValueError) as error:  # unreadable, not UTF-8, or a TOML error
        log.warning("%s: can't read it (%s); reading aloud stays on", path.name, error)
        return True
    value = table.get("read_aloud", True) if isinstance(table, dict) else True
    if not isinstance(value, bool):
        log.warning("mail-digest.toml: announce.read_aloud isn't true or false; using true")
        return True
    return value


def voice_set_up(venv: Path = AUDIOHUB_PROJECT / ".venv") -> bool:
    """True when the audiohub tool is installed (its venv exists)."""
    return venv.is_dir()


def speaks(path: Path = MODELS_PATH, venv: Path = AUDIOHUB_PROJECT / ".venv") -> bool:
    """True when the runner should speak: read_aloud is on and Voice is set up."""
    return read_aloud_on(path) and voice_set_up(venv)
