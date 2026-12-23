"""Raw rooms daemon replies (contract part 3) for one Full trust room, with full 64-hex ids.

You (Ali Khan) are a manager, Sam is online, Jo is offline, Priya is waiting to join; the chat
has three messages and the agent thread one ask and its reply. rooms_samples.py is the entry point.
Builders take `**changes` that replace top-level keys.
"""

from typing import Any

ROOM = "7f3a" * 16
OWN_KEY, SAM_KEY, JO_KEY, PRIYA_KEY = "aa01" * 16, "5b0d" * 16, "c0c0" * 16, "9f9f" * 16
REQUEST, DIGEST, ENTRY, INVITE, NODE = "e1" * 32, "d1" * 32, "f1" * 32, "ab" * 32, "0d" * 32
ASK, REPLY = "a1" * 32, "a2" * 32
REPO, SHARE = "1234abcd" * 2, "5ab3" * 8
TS = 1_766_343_600  # 2025-12-21T19:00:00Z

FINGERPRINTS = {
    OWN_KEY: "AA01-B2C3-D4E5-F6G7-H2J3-K4L5-M6N7-P2Q3",
    SAM_KEY: "5B0D-E4A8-D4E5-F6G7-H2J3-K4L5-M6N7-P2Q3",
    JO_KEY: "C0C0-7A2B-D4E5-F6G7-H2J3-K4L5-M6N7-P2Q3",
    PRIYA_KEY: "9F9F-0C1D-D4E5-F6G7-H2J3-K4L5-M6N7-P2Q3",
}
NAMES = {OWN_KEY: "Ali Khan", SAM_KEY: "Sam Reyes", JO_KEY: "Jo Park", PRIYA_KEY: "Priya Shah"}
CAN = {
    "kick_members": False,
    "kick_managers": False,
    "promote_demote": False,
    "grants": False,
    "powers": False,
    "settings": False,
    "mode": False,
    "end": False,
    "transfer": False,
    "clear": False,
}


LABEL_WORDS = {"you": "you", "known": "known: you share Ops", "new": "new to you"}


def person_of(key: str, role: str = "member", label: str = "known") -> dict[str, Any]:
    """The daemon's Person."""
    return {
        "key": key,
        "fingerprint": FINGERPRINTS[key],
        "name": NAMES[key],
        "role": role,
        "label": label,
        "label_text": LABEL_WORDS[label],
    }


def member(key: str, role: str = "member", **changes: Any) -> dict[str, Any]:
    """A member row of /admin/view."""
    return {
        "key": key,
        "fingerprint": FINGERPRINTS[key],
        "name": NAMES[key],
        "role": role,
        "standing": 1,
        "grants": [],
        "powers": [],
        "mode": "full_trust",
        "opted_in": True,
        "opt_in_text": None,
        **changes,
    }


def admin_view(**changes: Any) -> dict[str, Any]:
    """/admin/view."""
    can = {**CAN, "kick_members": True, "grants": True, "settings": True, "clear": True}
    return {
        "room": ROOM,
        "name": "Website project",
        "mode": "full_trust",
        "mode_name": "Full trust",
        "ended": False,
        "own_status": "member",
        "index_status": "member",
        "you": {"key": OWN_KEY, "role": "manager", "can": can},
        "members": [
            member(SAM_KEY, "owner", grants=["invite"]),
            member(OWN_KEY, "manager", powers=["invite", "clear"]),
            member(JO_KEY),
        ],
        "kicked": [],
        "settings": {"name": "Website project", "model": "sonnet", "payer": PAYER},
        "recovery_code_waiting": False,
        "opt_in_needed": False,
        **changes,
    }


PAYER = {"runs_on": "asker", "member": None, "include": [], "exclude": []}


def presence_view(**changes: Any) -> dict[str, Any]:
    """/presence/view. Its fingerprints are the short ones."""
    members = [
        {
            "key": key,
            "fingerprint": FINGERPRINTS[key][:9],
            "name": NAMES[key],
            "you": key == OWN_KEY,
            "online": key != JO_KEY,
            "last_seen": None if key == OWN_KEY else TS,
        }
        for key in (OWN_KEY, SAM_KEY, JO_KEY)
    ]
    return {
        "members": members,
        "typing": {"keys": [SAM_KEY], "text": "Sam Reyes is typing"},
        "seen": {"chat": [{"hash": "c3" * 32, "readers": [SAM_KEY], "text": "Seen"}], "agent": []},
        "settings": {"typing": True, "receipts": True},
        **changes,
    }


def sync_status(**changes: Any) -> dict[str, Any]:
    """/sync/status, with this room's row changed by `changes`."""
    row = {
        "room": ROOM,
        "head": "aa" * 32,
        "entries": 6,
        "items": 5,
        "accepted": 5,
        "own_status": "member",
        "own_mode": "full_trust",
        "peers": [
            {"node": NODE, "kind": "member", "online": True, "last_pull_ok": TS},
            {"node": "0e" * 32, "kind": "member", "online": False, "last_pull_ok": TS - 600},
        ],
        **changes,
    }
    return {"hello_open": True, "admitted": 2, "blocked": 0, "rooms": [row]}


def message(item: str, author: str, text: str, kind: str = "chat", **changes: Any) -> dict:
    """A Message of /chat/list."""
    return {
        "hash": item,
        "author": author,
        "fingerprint": FINGERPRINTS[author][:9],
        "mine": author == OWN_KEY,
        "ts": TS,
        "kind": kind,
        "text": text,
        "mentions": [],
        "mentions_me": False,
        "ask": None,
        "asker": None,
        "runner": None,
        **changes,
    }


CHAT = [
    message("c1" * 32, SAM_KEY, "Morning."),
    message("c2" * 32, OWN_KEY, "Hi.\nTests are red."),
    message("c3" * 32, OWN_KEY, "Looking now."),
]
AGENT_THREAD = [
    message(ASK, SAM_KEY, "Which test fails?", "ask", runner=SAM_KEY),
    message(REPLY, SAM_KEY, "`test_session` fails.", "reply", ask=ASK, asker=SAM_KEY),
]


def chat_list(body: dict[str, Any]) -> dict[str, Any]:
    """/chat/list for either thread."""
    messages = AGENT_THREAD if body.get("thread") == "agent" else CHAT
    return {"messages": messages, "next": None, "skipped": 0}
