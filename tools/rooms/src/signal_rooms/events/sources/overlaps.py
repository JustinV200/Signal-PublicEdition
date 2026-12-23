"""Our intent and another member's touch the same paths (spec 7.9a).

Part of events/sources. Only our own intents are compared with others', each pair once
(intent_index.py). Items never change, so a new path list is a new intent, hence a new pair. The
key holds both item hashes in order, so whichever arrives first gives the same event.
"""

from signal_rooms.code.intents import IntentRecord, warning_text
from signal_rooms.events.model import Found
from signal_rooms.events.sources.facts import RoomFacts


def overlap_events(facts: RoomFacts) -> list[Found]:
    """An `overlap` per pair of active intents that share paths, where one is ours."""
    records = [
        IntentRecord(record.author, record.hash, record.body["ts"], fields)
        for record, fields in facts.accepted("intent")
    ]
    index = facts.memory.intents
    found = []
    for warning in index.overlaps(records, facts.own_key, facts.now, facts.last_activity):
        mine, theirs = warning.new, warning.other
        data = {
            "thread": "agent",
            "repo": theirs.repo,
            "shared": list(warning.shared),
            "task": theirs.task,
            "text": warning_text(warning, facts.name_of),
        }
        key = "overlap:" + ":".join(sorted((mine.hash, theirs.hash)))
        found.append(Found(key, "overlap", theirs.author, max(mine.ts, theirs.ts), data))
    return found
