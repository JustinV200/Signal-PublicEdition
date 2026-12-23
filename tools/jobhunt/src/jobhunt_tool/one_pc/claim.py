"""`jobhunt runner take`: the owner makes this PC the one that applies to jobs."""

import hashlib
import json
import sys
from collections.abc import Callable
from pathlib import Path

from signal_jsonstate import write_json_atomic

from jobhunt_tool.errors import Refused
from jobhunt_tool.one_pc.rule import away_words, fleet_state_dir, runner_path

MACHINE_ID_PATH = Path("/etc/machine-id")
SENTENCE = "no other PC applies"
# arrival.json phases in which the move to this PC is over.
ARRIVED_PHASES = ("placed", "done")


def machine_id() -> str:
    """A stable id for this Linux machine. Raises OSError when /etc/machine-id can't be read."""
    raw = MACHINE_ID_PATH.read_bytes().strip()
    if not raw:
        raise OSError(f"{MACHINE_ID_PATH} is empty")
    return hashlib.sha256(b"signal-jobhunt\0" + raw).hexdigest()


def take(
    repo_root: Path,
    state_dir: Path,
    no_other_pc: bool,
    ask: Callable[[str], str] = input,
    platform: str = sys.platform,
) -> str:
    """Claim this PC, after the owner types SENTENCE. Returns the words to print.

    Raises Refused while a move is going, without the needed flag or with a wrong answer.
    """
    _refuse_while_away(repo_root)
    path = runner_path(state_dir)
    _confirm(path, _arrival(repo_root), no_other_pc, ask)
    _refuse_while_away(repo_root)  # a move may have started while the question waited
    if platform == "win32":
        if not path.exists():
            return "this PC can already apply to jobs"
        path.unlink()
        return "this PC can apply to jobs again"
    try:
        claim = {"v": 1, "machine": machine_id()}
    except OSError as err:
        raise Refused(f"this PC has no machine id: {err}") from err
    write_json_atomic(path, claim)
    return "this PC is now the one that applies to jobs"


def _refuse_while_away(repo_root: Path) -> None:
    words = away_words(repo_root)
    if words:
        raise Refused(words)


def _arrival(repo_root: Path) -> tuple[str, str | None] | None:
    """arrival.json's phase ("unreadable" when it can't be read) and the PC moved from, if it
    says. None with no file."""
    try:
        data = json.loads((fleet_state_dir(repo_root) / "arrival.json").read_bytes())
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (OSError, ValueError):
        return "unreadable", None
    data = data if isinstance(data, dict) else {}
    phase, other = data.get("phase"), data.get("peer_name")
    phase = phase if isinstance(phase, str) else "unreadable"
    return phase, other if isinstance(other, str) and other else None


def _confirm(
    path: Path,
    arrival: tuple[str, str | None] | None,
    no_other_pc: bool,
    ask: Callable[[str], str],
) -> None:
    """Have the owner type SENTENCE. Right after a move here the flag isn't needed."""
    if arrival is not None and arrival[0] not in ARRIVED_PHASES:
        raise Refused("the move isn't finished")
    if arrival is not None and not path.exists():
        moved = f"from {arrival[1]} to this PC" if arrival[1] else "to this PC"
        prompt = f"A move {moved} finished. If no other PC applies to jobs now, type '{SENTENCE}': "
    elif no_other_pc:
        prompt = f"Type '{SENTENCE}' to apply to jobs from this PC: "
    else:
        raise Refused(
            "only one PC may apply to jobs. If no other PC does, run this again with --no-other-pc"
        )
    try:
        answer = ask(prompt)
    except EOFError as err:
        raise Refused("nothing was typed, so nothing changed") from err
    if answer.strip() != SENTENCE:
        raise Refused(f"you didn't type '{SENTENCE}', so nothing changed")
