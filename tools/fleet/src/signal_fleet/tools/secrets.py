"""The secrets of a move, through pipes only: rooms' identity and the job-site passwords.

Nothing here is written to disk, put on a command line or quoted in a message.
"""

import json
import sys
from pathlib import Path

from signal_fleet.errors import FleetError
from signal_fleet.machine.switches import Run
from signal_fleet.tools.call import TIMEOUT_S, last_words, run_tool

SEND_REQUEST = b'{"v":1,"for":"fleet"}\n'
UNLOCK_TIMEOUT_S = 840  # the owner types a passphrase; under the old PC's 15 minutes
SEND_ACCOUNTS = ("tools", "jobhunt", "send-accounts.ps1")
ACCOUNTS = ("tools", "jobhunt", ".state", "accounts.json")


def _rooms(root: Path, run: Run, command: str, stdin: bytes | None = None) -> bytes:
    done = run_tool(root, run, "rooms", "identity", command, stdin=stdin, timeout_s=TIMEOUT_S)
    if done.code != 0:
        raise FleetError(f"`rooms identity {command}` failed: {last_words(done)}")
    return done.out


def send_rooms(root: Path, run: Run) -> bytes:
    """Everything rooms has sealed to this PC, as `receive` takes it.

    Raises:
        FleetError: one of the sealed files won't open (named). The move stops.
    """
    return _rooms(root, run, "send", SEND_REQUEST)


def receive_rooms(root: Path, run: Run, payload: bytes) -> None:
    """Reseal it on this PC, not usable yet.

    Raises:
        FleetError: rooms refused it.
    """
    _rooms(root, run, "receive", payload)


def activate_identity(root: Path, run: Run) -> None:
    """Start using the received identity, or only tidy an old one. Repeatable.

    Raises:
        FleetError: rooms refused.
    """
    _rooms(root, run, "activate")


def drop_identity(root: Path, run: Run) -> None:
    """Throw the received identity away.

    Raises:
        FleetError: rooms refused.
    """
    _rooms(root, run, "drop")


def _site_names(root: Path) -> list[str]:
    """The sites jobhunt has an account for, by name only."""
    try:
        return sorted(json.loads(root.joinpath(*ACCOUNTS).read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, TypeError):
        return []


def job_logins(root: Path, run: Run, say) -> bytes | None:
    """The job-site logins as `vault import` takes them, or None when there are none.

    Only Windows can open the passwords. Elsewhere, and when the script fails, every site goes
    by name only, so that the checklist names it.
    """
    sites = _site_names(root)
    if not sites:
        return None
    if sys.platform == "win32" and root.joinpath(*SEND_ACCOUNTS).is_file():
        argv = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"]
        done = run([*argv, str(root.joinpath(*SEND_ACCOUNTS))], cwd=root, timeout_s=TIMEOUT_S)
        if done.code == 0 and done.out.strip():
            return done.out
        say(
            f"The job-site passwords couldn't be read ({last_words(done)}). They stay on this "
            "PC; the checklist on the new one names each site."
        )
    by_name = {"v": 1, "logins": [], "pending": [], "unopened": sites}
    return json.dumps(by_name).encode("utf-8")


def import_logins(root: Path, run: Run, payload: bytes, ask, say) -> dict[str, list[str]]:
    """Put the logins into this PC's vault, asking the owner when that doesn't work.

    Returns:
        Site names by what the checklist says of them: "pending", "unopened", "skipped".

    Raises:
        FleetError: the payload isn't the script's.
    """
    try:
        data = json.loads(payload)
        sites = [str(login["site"]) for login in data["logins"]]
        left = {name: [str(site) for site in data[name]] for name in ("pending", "unopened")}
    except (ValueError, KeyError, TypeError):
        # `from None`: the original error could quote a password.
        raise FleetError("the job-site logins arrived unreadable") from None
    left["skipped"] = []
    while sites:
        say(f"\nPutting {len(sites)} job-site logins into this PC's vault. It may ask for the")
        say("vault's passphrase in a window of its own.")
        done = run_tool(root, run, "vault", "import", stdin=payload, timeout_s=UNLOCK_TIMEOUT_S)
        if done.code == 0:
            break
        say(f"The vault didn't take them: {last_words(done)}")
        say("If there is no vault yet, run `uv run --project tools/vault vault init` in another")
        say("window on this PC first.")
        if ask("Type `skip` to leave them out, or press Enter to try again: ").strip() == "skip":
            left["skipped"] = sites
            break
    return left
