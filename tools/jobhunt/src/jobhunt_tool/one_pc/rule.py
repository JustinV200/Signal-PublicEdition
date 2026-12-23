"""The one-PC rule: may this PC start a job run? Read by every run and status, on both systems.

Two files decide. tools/fleet/.state/away.json (written by the move tool) stops any PC.
.state/runner.json holds this PC's claim ({"v":1,"machine":"<hex>"}), or "let go"
({"v":1,"machine":null}). No runner.json is today's Windows PC; a Linux PC needs a claim.
"""

import json
import sys
from pathlib import Path

NOT_THIS_PC = (
    "this PC isn't the one that applies to jobs. "
    "In your own terminal: uv run --project tools/jobhunt jobhunt runner take"
)
_AWAY = "this PC doesn't apply to jobs: Signal is moving, or has moved, to {}"


def fleet_state_dir(repo_root: Path) -> Path:
    """Where the move tool keeps away.json and arrival.json."""
    return repo_root / "tools" / "fleet" / ".state"


def runner_path(state_dir: Path) -> Path:
    """This PC's claim file."""
    return state_dir / "runner.json"


def away_words(repo_root: Path) -> str | None:
    """Words while away.json exists (unreadable counts as existing), else None."""
    other = "another PC"
    try:
        data = json.loads((fleet_state_dir(repo_root) / "away.json").read_bytes())
        if isinstance(data, dict) and isinstance(data.get("other"), str) and data["other"]:
            other = data["other"]
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (OSError, ValueError):
        pass  # it's there but can't be read: still away
    return _AWAY.format(other)


def may_run(repo_root: Path, state_dir: Path, platform: str = sys.platform) -> str | None:
    """None when this PC may start a run, else the words saying why not.

    Windows with no runner.json may run (as before). Any runner.json there refuses: only Linux
    writes claims, so one on Windows is "let go" or was copied from another machine.
    """
    words = away_words(repo_root)
    if words:
        return words
    try:
        claim = json.loads(runner_path(state_dir).read_bytes())
    except FileNotFoundError:
        return None if platform == "win32" else NOT_THIS_PC
    except (OSError, ValueError):
        return NOT_THIS_PC
    if platform != "win32" and _names_this_machine(claim):
        return None
    return NOT_THIS_PC


def _names_this_machine(claim: object) -> bool:
    # Imported here: claim.py imports this module at its top.
    from jobhunt_tool.one_pc import claim as claims

    if not isinstance(claim, dict) or claim.get("v") != 1:
        return False
    try:
        return claim.get("machine") == claims.machine_id()
    except OSError:
        return False
