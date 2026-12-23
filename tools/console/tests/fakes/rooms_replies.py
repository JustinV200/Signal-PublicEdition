"""Raw daemon replies for joining, the log, files, the agent and skills (see rooms_samples.py)."""

from fakes.rooms_room import (
    ASK,
    DIGEST,
    ENTRY,
    FINGERPRINTS,
    INVITE,
    OWN_KEY,
    PAYER,
    PRIYA_KEY,
    REQUEST,
    ROOM,
    SAM_KEY,
    TS,
    person_of,
)

JOIN_REQUESTS = {
    "requests": [
        {
            "request": REQUEST,
            "joiner": person_of(PRIYA_KEY, label="new"),
            "via": "code",
            "approved": [],
            "waiting_on": [person_of(OWN_KEY, "manager", "you")],
            "you_can_vote": True,
            "you_can_override": False,
        }
    ]
}
SUMMARY = {
    "room": ROOM,
    "name": "Website project",
    "members": [person_of(SAM_KEY, "owner"), person_of(OWN_KEY, "manager", "you")],
    "mode": "full_trust",
    "mode_line": "Full trust: files, skills and the room agent.",
    "allows": {
        "shared_folder": True,
        "room_skills": True,
        "room_agent": True,
        "requests_to_your_main": True,
        "code_wip_sharing": True,
        "intents": True,
    },
    "payer": {"runs_on": "asker", "member": None, "text": "Each member's asks run on their PC."},
    "join_report": {"automatic": ["Your computer"], "opt_in": ["Files"], "opt_in_ticked": []},
    "ip_notice": "Joining shares your IP address with members",
    "full_trust_warning": ["Files sync to your disk."],
    "hash": DIGEST,
}
JOIN_STATUS = {
    "room": ROOM,
    "name": "Website project",
    "stage": "requested",
    "log_ready": False,
    "votes": {"approved": [], "waiting_on": [person_of(SAM_KEY, "owner")], "text": ""},
    "unknown_members": [],
    "text": "Waiting for Sam Reyes.",
}
INVITES = {
    "invites": [
        {
            "room": "c0de" * 16,
            "room_name": "Book club",
            "create": {"body": {"mode": "chat_only"}},
            "invite": INVITE,
            "expires": TS + 86_400,
            "inviter": person_of(SAM_KEY),
        }
    ]
}
CODES = {
    "codes": [
        {
            "code_entry": ENTRY,
            "author": person_of(OWN_KEY, "manager", "you"),
            "expires": TS + 900,
            "seconds_left": 900,
            "open_here": True,
            "public": "ABCDE",
            "failed": 0,
        }
    ]
}
LOG = {
    "rows": [
        {
            "hash": ENTRY,
            "op": "kick",
            "author": SAM_KEY,
            "fingerprint": FINGERPRINTS[SAM_KEY],
            "seq": 3,
            "ts": TS,
            "parent": None,
            "state": "placed",
            "reason": None,
            "index": 2,
        }
    ]
}
FILES = {
    "rows": [
        {
            "path": "shared/api.ts",
            "size": 1800,
            "author": SAM_KEY,
            "version": DIGEST,
            "ts": TS,
            "state": "synced",
            "synced_at": TS,
            "executable": False,
            "conflict": False,
            "agent": "Mgr: CI",
        }
    ],
    "last_synced": TS,
}
AGENT_STATUS = {
    "enabled": True,
    "mode": "full_trust",
    "payer": PAYER,
    "runners": [SAM_KEY],
    "asks": [
        {
            "ask": ASK,
            "asker": SAM_KEY,
            "runner": SAM_KEY,
            "since": TS,
            "state": "working",
            "run": "run-1",
        }
    ],
    "contributing": False,
    "thread_pct": 34,
    "last_compact": {"by": SAM_KEY, "ts": TS},
    "last_clear": None,
    "last_error": None,
}
AGENT_ACCESS = {
    "tool_picks": ["Read"],
    "room_full_auto": False,
    "contribute": None,
    "contributing": False,
}
HELD_DELETES = {"held": 0, "sample": []}
SKILLS = {
    "available": True,
    "reason": None,
    "auto_approve": False,
    "skills": [
        {
            "name": "triage",
            "digest": DIGEST,
            "file_count": 1,
            "total_bytes": 40,
            "state": "Not approved",
            "description": "Sorts new issues.",
            "problem": None,
        }
    ],
}
SKILL_REVIEW = {
    "name": "triage",
    "digest": DIGEST,
    "file_count": 1,
    "total_bytes": 9,
    "files": [
        {
            "path": "SKILL.md",
            "size": 9,
            "sha256": DIGEST,
            "author": SAM_KEY,
            "binary": False,
            "text": "# Triage\n",
        }
    ],
}
