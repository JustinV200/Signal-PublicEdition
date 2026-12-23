"""The away check: is Signal switched off here because it's moving, or has moved, to another PC?

`fleet migrate` keeps tools/fleet/.state/away.json while that holds. The daemon reads it before
it binds, and ensure_daemon before it starts one. tools/setup has its own copy (tools are
standalone).
"""

import json
from pathlib import Path

AWAY_FILE = Path("tools", "fleet", ".state", "away.json")
OFF = "Signal is off on this PC"
SENTENCES = {
    "moving": OFF + " while it moves to {other}. See `fleet status`.",
    "moved": OFF + ": it has moved to {other}. See `fleet status`.",
    "arriving": OFF + " until the move from {other} is finished. See `fleet status`.",
}
UNCLEAR = OFF + " because of a move to or from another PC. See `fleet status`."


def away_words(repo_root: Path) -> str | None:
    """Why Signal is off in `repo_root`'s checkout, in words, or None when it isn't.

    A file that's there but can't be read counts as present: better off than on twice.
    """
    try:
        data = json.loads((repo_root / AWAY_FILE).read_text(encoding="utf-8"))
        sentence, other = SENTENCES[data["state"]], str(data["other"])
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError):
        return UNCLEAR
    return sentence.format(other=other) if other else UNCLEAR
