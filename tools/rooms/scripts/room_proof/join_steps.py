"""Steps the join scenarios share: console calls, pairing with a code, waiting for a stage.

Used by scenario_join.py (and the invite scenario that follows it). Every call goes through the
install's console token, because creating, pairing, confirming and voting are console-only.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from installs import wait_for  # noqa: E402
from proof_install import Install  # noqa: E402
from remote.calls import load_identity  # noqa: E402

from signal_rooms.daemon.client import DaemonError  # noqa: E402
from signal_rooms.identity import fingerprint  # noqa: E402

PAIR_TIMEOUT_S = 90
SUMMARY_WAIT_S = 60
EMAIL = "proof@example.com"
CARD_WAIT_S = 60


def call(
    install: Install, path: str, body: dict, console: bool = True, timeout_s: float = 10
) -> dict | str:
    """One daemon call: the reply dict, or the error text when it was refused or failed."""
    client = install.console if console else install.client
    try:
        return client.call(path, body, timeout_s)
    except DaemonError as error:
        return str(error)


def key_of(install: Install) -> str:
    """The install's identity key (64 hex)."""
    return load_identity(install.state_dir).identity_public_key


def fingerprint_of(install: Install) -> str:
    """The install's key fingerprint, as the summary and the cards show it."""
    return fingerprint(bytes.fromhex(key_of(install)))


def wait_stage(install: Install, room: str, stage: str, timeout_s: float) -> dict | None:
    """The join status once it reaches `stage` (None if it doesn't in time)."""

    def probe() -> dict | None:
        reply = call(install, "/join/status", {"room": room})
        return reply if isinstance(reply, dict) and reply["stage"] == stage else None

    return wait_for(probe, timeout_s)


def wait_request(install: Install, room: str, joiner: str, timeout_s: float) -> dict | None:
    """The open request card of the joiner with fingerprint `joiner` (None if none shows up)."""

    def probe() -> dict | None:
        reply = call(install, "/join/requests", {"room": room})
        cards = reply["requests"] if isinstance(reply, dict) else []
        return next((c for c in cards if c["joiner"]["fingerprint"] == joiner), None)

    return wait_for(probe, timeout_s)


def read_summary(install: Install, room: str) -> dict | None:
    """The summary once the room's log is here (None if it isn't in time)."""

    def probe() -> dict | None:
        reply = call(install, "/join/summary", {"room": room})
        return reply["summary"] if isinstance(reply, dict) and reply["ready"] else None

    return wait_for(probe, SUMMARY_WAIT_S)


def pair_and_confirm(install: Install, code: str, trust: bool = True) -> str | None:
    """Pair with `code`, read the summary and confirm it; the room id (None if a step failed)."""
    paired = call(install, "/join/pair", {"code": code}, timeout_s=PAIR_TIMEOUT_S)
    if not isinstance(paired, dict):
        return None
    room = paired["room"]
    summary = read_summary(install, room)
    body = {"room": room, "email": EMAIL, "email_consent": True, "trust_confirm": trust}
    sent = summary and call(install, "/join/confirm", {**body, "summary": summary["hash"]})
    return room if isinstance(sent, dict) else None


def vote_on(voter: Install, room: str, joiner: Install, choice: str) -> dict | str | None:
    """`voter` waits for the joiner's request card and votes `choice` on it (None: no card)."""
    card = wait_request(voter, room, fingerprint_of(joiner), CARD_WAIT_S)
    body = {"room": room, "request": card["request"], "choice": choice} if card else None
    return call(voter, "/join/vote", body) if body else None
