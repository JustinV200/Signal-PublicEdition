"""Other members' chat and agent lines; a line that names us is a mention.

Part of events/sources.
"""

from signal_rooms.events.model import Found
from signal_rooms.events.sources.facts import RoomFacts


def messages(facts: RoomFacts) -> list[Found]:
    """One `message` or `mention` per readable line of either thread that isn't ours."""
    found = []
    for which in ("chat", "agent"):
        thread = facts.thread(which)
        # A Clear can arrive together with lines from before it, so finished stretches count too.
        for line in (line for part in (*thread.archived, thread.messages) for line in part):
            if line.author == facts.own_key or line.text is None:  # compact items have no text
                continue
            kind = "mention" if facts.mentions_me(line.mentions) else "message"
            data = {"hash": line.hash, "thread": which, "text": line.text}
            found.append(Found(f"item:{line.hash}", kind, line.author, line.ts, data))
    return found
