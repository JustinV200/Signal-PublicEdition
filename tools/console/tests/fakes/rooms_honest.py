"""Random honest daemon replies for the three things a person approves (see test_told.py).

Values are what the daemon can really send. Members' names, odd and long, are in every text the
daemon puts names in. Also: no name, blank and binary files, a voided entry with an impossible
time, and fields the daemon may leave out.
"""

import random
from typing import Any

MODES = ("full_trust", "secure", "read_only_agent", "chat_only")
PAYERS = ("asker", "owner", "member")
BLANK_NAMES = ("\ue000", "\u3164")  # the daemon allows both, and neither shows anything
NAMES = ("Sam Reyes", "a  b\u00a0c", "\u674e \U0001f680", "N" * 64, *BLANK_NAMES)
FINGERPRINT = "5B0D-E4A8-D4E5-F6G7-H2J3-K4L5-M6N7-P2Q3"
MANY = 20  # machines in a long payer text; test_whole_pages.py has the longest
FILES = ((False, "# Triage\n"), (False, ""), (False, " \u200b\n"), (True, None))


def _hex(rng: random.Random) -> str:
    return f"{rng.getrandbits(256):064x}"


def _person(rng: random.Random) -> dict[str, Any]:
    name = rng.choice(NAMES)
    labels = {
        "you": "you",
        "known": f"known: you share {rng.choice(NAMES)} (as {name})",
        "different_key": f"Not the {name} you know: different key",
        "new": "new to you",
    }
    label = rng.choice(tuple(labels))
    return {
        "key": _hex(rng),
        "fingerprint": FINGERPRINT,
        "name": rng.choice((name, None)),
        "role": rng.choice(("owner", "manager", "member")),
        "label": label,
        "label_text": labels[label],
    }


def _payer_text(rng: random.Random, runs_on: str) -> str:
    """Who pays, in words; the machines named may be as many as the setting holds."""
    if runs_on == "member":
        return f"{rng.choice(NAMES)}'s machine"
    machines = ", ".join(f"{rng.choice(NAMES)} (K7Q4-MZ2A)" for _ in range(rng.choice((1, MANY))))
    if runs_on == "owner":
        return f"The owner's machine, only for {machines}, except {machines}"
    return rng.choice(("Each asker's own machine", f"Each asker's own machine, except {machines}"))


def summary(rng: random.Random, seed: int) -> dict[str, Any]:
    """A Summary; the seed picks the mode and who pays, so 12 seeds cover every pair."""
    mode, runs_on = MODES[seed % 4], PAYERS[seed % 3]
    allows = ("shared_folder", "room_skills", "room_agent", "requests_to_your_main")
    return {
        "room": _hex(rng),
        "name": rng.choice(NAMES),
        "members": [_person(rng) for _ in range(rng.randint(1, 3))],
        "mode": mode,
        "mode_line": "Just talk.",
        "allows": {f: rng.random() < 0.5 for f in (*allows, "code_wip_sharing", "intents")},
        "payer": {
            "runs_on": runs_on,
            "member": _person(rng) if runs_on == "member" else None,
            "text": _payer_text(rng, runs_on),
        },
        "join_report": {
            "automatic": ["Your computer", "Your plan"],
            "opt_in": ["Files"],
            "opt_in_ticked": [],
        },
        "ip_notice": "Joining shares your IP address with members",
        "full_trust_warning": ["Files sync.", "Skills run."] if mode == "full_trust" else None,
        "hash": _hex(rng),
    }


def review(rng: random.Random, _seed: int) -> dict[str, Any]:
    """A /skills/review reply with one of each kind of file."""
    files = [
        {
            "path": rng.choice(("SKILL.md", "my\u00a0 notes.txt", "a/b.md")),
            "size": rng.randrange(9999),
            "sha256": _hex(rng),
            "author": "JEFD-UKLI",
            "binary": binary,
            "text": text,
            **({"note": "binary, not shown"} if binary else {}),
        }
        for binary, text in FILES
    ]
    return {
        "name": rng.choice(("triage", "s" * 64)),
        "digest": _hex(rng),
        "file_count": len(files),
        "total_bytes": rng.randrange(9999),
        "files": files,
    }


def _void(rng: random.Random) -> dict[str, Any]:
    return {
        "hash": _hex(rng),
        "op": rng.choice(("kick", "grant", "new_op")),
        "author": _hex(rng),
        "fingerprint": FINGERPRINT,
        "seq": 3,
        "ts": rng.choice((0, 1_766_343_600, 2**53 - 1)),
        "parent": _hex(rng),
        "state": "placed",
        "reason": None,
        "index": 2,
        "depends": rng.random() < 0.5,
    }


def preview(rng: random.Random, seed: int) -> dict[str, Any]:
    """An /admin/preview reply that can be confirmed, now or with the recovery code."""
    is_checked = seed % 2 == 0
    name = rng.choice(NAMES)
    lines = [
        f"{name} keeps their old copy but gets nothing new.",
        f"This also changes: {name} ({FINGERPRINT}) is no longer a manager.",
        "x" * 900,
    ]
    return {
        "op": "kick" if is_checked else "rotate_owner_key",
        "allowed": True if is_checked else None,
        "reason": None if is_checked else "Checked when you confirm with your recovery code.",
        "needs_dialog": rng.random() < 0.5,
        "title": "Kick this member?",
        "fingerprint": FINGERPRINT if is_checked else None,
        "lines": lines[: rng.randint(0, 3)],
        "voids": [] if is_checked else [_void(rng) for _ in range(2)],
    }
