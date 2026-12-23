"""Raw daemon replies for reports, the relay, code, settings and people (see rooms_samples.py)."""

import os
from typing import Any

from fakes.rooms_room import (
    FINGERPRINTS,
    JO_KEY,
    NODE,
    OWN_KEY,
    REPO,
    ROOM,
    SAM_KEY,
    SHARE,
    TS,
)

# The daemon is local, so its folders are this system's kind of path.
ROOMS_HOME = "C:\\Users\\me\\Signal Rooms" if os.name == "nt" else "/home/me/Signal Rooms"
REPORT_MINE = {
    "report": {"opt_in": {"information": "Laptop, evenings"}},
    "sending": False,
    "opt_in": {
        "ticked": ["information"],
        "files": [],
        "information": "Laptop, evenings",
        "scripts": [],
    },
}
REPORT_LIST = {
    "reports": [
        {
            "key": SAM_KEY,
            "fingerprint": FINGERPRINTS[SAM_KEY],
            "name": "Sam Reyes",
            "at": TS,
            "report": {
                "v": 1,
                "tools": [{"id": "rooms", "name": "Rooms", "shared": True}],
                "computer": {"os": "Windows 11", "gpus": [{"name": "RTX", "vram_gb": 8}]},
                "claude": {"plan": "max", "weekly_left_pct": 60},
                "skills": ["triage"],
                "mcp_servers": [],
                "opt_in": {},
            },
        }
    ]
}
MEMBER_RELAY = {
    "on": False,
    "running": False,
    "url": None,
    "clients": 0,
    "reached": False,
    "error": None,
    "offers": 0,
}
REPOS = {
    "repos": [
        {
            "id": REPO,
            "path": "C:\\code\\website",
            "remote": "https://github.com/example/website.git",
            "remote_key": "github.com/example/website",
            "remote_name": "origin",
            "linked_at": TS,
            "rules": {
                "shared": True,
                "branches": None,
                "folders": None,
                "exclude": ["data/"],
                "builtin_exclude": [".env"],
            },
        }
    ]
}
SHARES = {
    "pending": [
        {
            "id": SHARE,
            "name": "notes.md",
            "source": "docs/notes.md",
            "repo": "website",
            "branch": "main",
            "agent": "Mgr: CI",
            "size": 120,
            "why": "setting",
            "asked_at": TS,
        }
    ]
}
STATUS = {
    "node_id": NODE,
    "fingerprint": FINGERPRINTS[OWN_KEY],
    "display_name": "Ali Khan",
    "machine_name": "laptop",
    "relays": {"mode": "public", "urls": []},
    "relay_only": False,
    "sidecar": {"running": True, "restarts": 0, "home_relay": None, "direct_addrs": []},
}
ROOMS_LIST = {
    "rooms": [
        {
            "id": ROOM,
            "name": "Website project",
            "folder": os.path.join(ROOMS_HOME, "Website project"),
            "status": "member",
            "added_at": TS,
            "mode": "full_trust",
            "own_mode": "full_trust",
            "role": "manager",
            "last_activity": TS,
        }
    ]
}
INVITE_PEOPLE = {
    "people": [
        {
            "key": JO_KEY,
            "name": "Jo Park",
            "fingerprint": FINGERPRINTS[JO_KEY],
            "node": NODE,
            "via_room": ROOM,
            "via_room_name": "Website project",
        }
    ]
}
DM_ROOM, DM_OLDER = "d1" * 32, "d2" * 32


def dm_listed(**changes: Any) -> dict[str, Any]:
    """A `/dm/list` row: an open direct message with Sam."""
    return {
        "room": DM_ROOM,
        "person": SAM_KEY,
        "name": "Sam Reyes",
        "fingerprint": FINGERPRINTS[SAM_KEY],
        "state": "open",
        "folder": False,
        "you": False,
        "them": False,
        "files_folder": None,
        "blocked": False,
        "older": [],
        **changes,
    }


DM_REQUEST = {
    "person": JO_KEY,
    "name": "Jo Park",
    "fingerprint": FINGERPRINTS[JO_KEY],
    "room": {"id": ROOM, "name": "Website project"},
    "at": TS,
}
PREVIEW = {
    "op": "kick",
    "allowed": True,
    "reason": None,
    "needs_dialog": True,
    "title": "Kick this member?",
    "fingerprint": FINGERPRINTS[JO_KEY],
    "lines": ["Jo Park keeps their old copy but gets nothing new."],
    "voids": [],
}
