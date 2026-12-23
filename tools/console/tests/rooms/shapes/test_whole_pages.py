"""The whole page for one reply of each kind a person approves, written out by hand.

Every value is different, so one shown in another's place fails here; test_told.py only checks
that a value is somewhere on the page.
"""

import pytest
from fakes import rooms_samples as sample

from signal_console.rooms import shapes

ALLOWS = {
    "shared_folder": "sharedFolder",
    "room_skills": "roomSkills",
    "room_agent": "roomAgent",
    "requests_to_your_main": "requestsToYourMain",
    "code_wip_sharing": "codeWipSharing",
    "intents": "intents",
}
LONG = "N" * 64  # the longest name; the texts that hold it are never cut
LOOKALIKE = f"Not the {LONG} you know: different key"
MACHINES = ", ".join(f"{LONG} (K7Q4-MZ2A)" for _ in range(256))
PAYER = f"Only on {MACHINES}, except {MACHINES}"  # the setting names up to 256 of each
A, B, C = "a1" * 32, "b2" * 32, "c3" * 32


@pytest.mark.parametrize("on", ALLOWS)
def test_the_whole_summary(on):
    payer = {**sample.person_of(sample.JO_KEY), "label": "new", "label_text": "new to you"}
    other = {**sample.person_of(sample.SAM_KEY, "owner"), "name": LONG}
    raw = {
        "room": A,
        "name": "Website project",
        "members": [
            {**other, "label": "different_key", "label_text": LOOKALIKE},
            sample.person_of(sample.OWN_KEY, "manager", "you"),
        ],
        "mode": "full_trust",
        "mode_line": "For people you trust.",
        "allows": {field: field == on for field in ALLOWS},
        "payer": {"runs_on": "member", "member": payer, "text": PAYER},
        "join_report": {"automatic": ["Your OS", "Your plan"], "opt_in": ["Files"]},
        "ip_notice": "Joining shares your IP address.",
        "full_trust_warning": ["Files sync.", "Skills run."],
        "hash": B,
    }
    assert shapes.room_summary(raw) == {
        "room": A,
        "name": "Website project",
        "members": [
            {
                "key": sample.SAM_KEY,
                "keyShort": "5B0D E4A8",
                "keyFull": "5B0D-E4A8-D4E5-F6G7-H2J3-K4L5-M6N7-P2Q3",
                "name": LONG,
                "role": "owner",
                "label": "different_key",
                "labelText": LOOKALIKE,
            },
            {
                "key": sample.OWN_KEY,
                "keyShort": "AA01 B2C3",
                "keyFull": "AA01-B2C3-D4E5-F6G7-H2J3-K4L5-M6N7-P2Q3",
                "name": "Ali Khan",
                "role": "manager",
                "label": "you",
                "labelText": "you",
            },
        ],
        "mode": "full_trust",
        "modeLine": "For people you trust.",
        "allows": {ours: theirs == on for theirs, ours in ALLOWS.items()},
        "model": None,
        "payer": {
            "runsOn": "member",
            "member": {
                "key": sample.JO_KEY,
                "keyShort": "C0C0 7A2B",
                "keyFull": "C0C0-7A2B-D4E5-F6G7-H2J3-K4L5-M6N7-P2Q3",
                "name": "Jo Park",
                "role": "member",
                "label": "new",
                "labelText": "new to you",
            },
            "text": PAYER,
        },
        "joinReport": {"automatic": ["Your OS", "Your plan"], "optIn": ["Files"]},
        "ipNotice": "Joining shares your IP address.",
        "fullTrustWarning": ["Files sync.", "Skills run."],
        "hash": B,
    }


def test_the_whole_review():
    text = {"path": "SKILL.md", "size": 9, "sha256": B, "binary": False, "text": "# Triage\n"}
    data = {"path": "a\u00a0b.bin", "size": 7, "sha256": C, "binary": True, "text": None}
    note = {"note": "binary, not shown"}
    raw = {
        "name": "triage",
        "digest": A,
        "file_count": 2,
        "total_bytes": 16,
        "files": [{**text, "author": "5B0D-E4A8"}, {**data, "author": "C0C0-7A2B", **note}],
    }
    page = {
        "name": "triage",
        "source": "room Website project",
        "digest": A,
        "fileCount": 2,
        "totalBytes": 16,
        "files": [text, {**data, **note}],
        "diff": None,
    }
    assert shapes.skill_review(raw, "Website project") == page
    assert shapes.skill_review(raw, None)["source"] == "a room whose name couldn't be read"


def test_the_whole_preview():
    entry = {**sample.LOG["rows"][0], "depends": False}
    second = {**entry, "depends": True, "hash": A, "op": "grant", "author": sample.JO_KEY, "ts": 0}
    raw = {
        "op": "rotate_owner_key",
        "allowed": None,
        "reason": "Checked with your code.",
        "needs_dialog": True,
        "title": "Replace the owner key?",
        "fingerprint": sample.FINGERPRINTS[sample.PRIYA_KEY],
        "lines": ["First.", f"{LONG} loses it."],
        "voids": [entry, {**second, "fingerprint": sample.FINGERPRINTS[sample.JO_KEY]}],
    }
    names = shapes.names_of(sample.admin_view())
    by = {"role": None, "label": None, "labelText": ""}
    assert shapes.action_preview(raw, names) == {
        "op": "rotate_owner_key",
        "allowed": None,
        "reason": "Checked with your code.",
        "needsDialog": True,
        "title": "Replace the owner key?",
        "fingerprint": "9F9F-0C1D-D4E5-F6G7-H2J3-K4L5-M6N7-P2Q3",
        "lines": ["First.", f"{LONG} loses it."],
        "voids": [
            {
                "id": sample.ENTRY,
                "at": "2025-12-21T19:00:00.000+00:00",
                "by": {
                    "key": sample.SAM_KEY,
                    "keyShort": "5B0D E4A8",
                    "keyFull": "5B0D-E4A8-D4E5-F6G7-H2J3-K4L5-M6N7-P2Q3",
                    "name": "Sam Reyes",
                    **by,
                },
                "op": "kick",
                "words": "Sam Reyes removed a member",
                "dropped": None,
            },
            {
                "id": A,
                "at": "1970-01-01T00:00:00.000+00:00",
                "by": {
                    "key": sample.JO_KEY,
                    "keyShort": "C0C0 7A2B",
                    "keyFull": "C0C0-7A2B-D4E5-F6G7-H2J3-K4L5-M6N7-P2Q3",
                    "name": "Jo Park",
                    **by,
                },
                "op": "grant",
                "words": "Jo Park changed a member's grants",
                "dropped": None,
            },
        ],
    }
