"""What has become of an event's brief entry (the `brief` column).

Part of events/store.
"""

# WITHDRAWN: it was waiting when the room refused its item; it waits again if the item returns.
BRIEF_NONE, BRIEF_PENDING, BRIEF_DONE, BRIEF_GAVE_UP, BRIEF_WITHDRAWN = range(5)
