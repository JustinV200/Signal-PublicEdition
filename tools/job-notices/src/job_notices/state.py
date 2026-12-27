"""What was already sent, so nothing is emailed twice. One JSON file in .state/."""

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

MAX_KEPT = 2000


@dataclass
class State:
    """Saved after every email.

    rundown_through, week_through: the last day (ISO) a rundown or weekly total covered.
    mail_checked_until: Unix time the inbox was searched up to.
    standouts, replies: job keys and Gmail message ids already handled.
    """

    rundown_through: str = ""
    week_through: str = ""
    mail_checked_until: int = 0
    standouts: list[str] = field(default_factory=list)
    replies: list[str] = field(default_factory=list)


def load_state(path: Path) -> State:
    """The saved state, or a fresh one when there's no file.

    Raises:
        OSError, ValueError, TypeError: The file is there but unreadable. Starting fresh
            would send old emails again, so the run stops instead.
    """
    if not path.exists():
        return State()
    return State(**json.loads(path.read_text(encoding="utf-8")))


def save_state(path: Path, state: State) -> None:
    """Write atomically, keeping the newest MAX_KEPT keys of each list."""
    state.standouts = state.standouts[-MAX_KEPT:]
    state.replies = state.replies[-MAX_KEPT:]
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(asdict(state), indent=1), encoding="utf-8")
    os.replace(temp, path)
