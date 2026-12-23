"""Which room skill reviews this server handed to a page: only those can be approved.

A second `ShownSkills` holds the waiting files handed over whole, by (room, share id) and hash.
"""

from collections import OrderedDict

MAX_SKILLS = 200


class ShownSkills:
    """The last complete review's digest per (room, skill), in memory only."""

    def __init__(self) -> None:
        self._digests: OrderedDict[tuple[str, str], str] = OrderedDict()

    def opened(self, room: str, name: str, digest: str) -> None:
        """Note that the review with `digest` was handed over; the oldest note goes first."""
        self._digests.pop((room, name), None)
        self._digests[room, name] = digest
        while len(self._digests) > MAX_SKILLS:
            self._digests.popitem(last=False)

    def is_shown(self, room: str, name: str, digest: str) -> bool:
        """Whether that exact review was the last one handed over. "" (incomplete) never is."""
        return bool(digest) and self._digests.get((room, name)) == digest
