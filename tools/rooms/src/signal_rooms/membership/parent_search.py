"""Which parent to try next for a draft, from what the earlier trials lost.

Part of membership; entry_parent.py runs the trials. Every fact a trial lost was made so by some
placed entry (`entry_judge.Setters`); a draft with that entry behind it keeps the fact.
"""

from collections import Counter
from collections.abc import Iterable

from signal_rooms.membership.entry_judge import TIERS, Fact, Setters, tier
from signal_rooms.membership.log_copy import LoggedRoom

HEAVY_WEIGHT = 2  # weights are 0 for a must, else 1 + the fact's tier; up to 2 is about people
OWN_LAST_AFTER, ADMISSION_AFTER = 3, 5  # after how many parents


class ParentSearch:
    """Chooses the next parent: the placed entry with the most behind it that trials lost.

    Twice it is the author's own last entry or their admission instead (OWN_LAST_AFTER,
    ADMISSION_AFTER). What those build on already counts as built on by the author, so a draft
    there pulls no new branch ahead: that helps when no single entry has everything needed.
    """

    def __init__(self, room: LoggedRoom, author: str, tried: str, allowed: frozenset[str]) -> None:
        """For a draft by `author` that was already `tried` on one parent; only `allowed` entries
        come next."""
        self._view = room.view
        self._parent_of = {
            h: r.body["parent"] for h in room.log.hashes() if (r := room.log.get(h)) is not None
        }
        self._setters = Setters(room.view)
        self._needed: dict[str, int] = {}  # entry to build on -> 0 (a must), or 1 + its tier
        self._tried, self._allowed = {tried}, allowed
        own = self._view.latest(lambda h: room.log.get(h).author == author)
        self._quiet = {
            OWN_LAST_AFTER: own,
            # What let them in: `admitted` names their request, from before the votes on it.
            ADMISSION_AFTER: self._setters.of([("epoch", author)])["epoch", author],
        }

    def allow_all(self) -> None:
        """Let every placed entry be a parent from now on."""
        self._allowed = frozenset(self._view.order)

    def need(self, must: Iterable[Fact], lost: Iterable[Fact]) -> None:
        """Remember the entries that made these facts of today so: `must` or the change doesn't
        take effect, `lost` or something else changes."""
        weights = {fact: tier(fact) + 1 for fact in lost} | dict.fromkeys(must, 0)
        for fact, entry in self._setters.of(weights).items():
            if entry is not None:
                self._needed[entry] = min(weights[fact], self._needed.get(entry, len(TIERS)))

    def next(self) -> str | None:
        """The best untried parent, or None.

        First come those with heavy entries behind them that aren't all behind one parent already
        tried, so a crowd of entries on one branch can't use up the trials. Then the needed entries
        behind it count, weight by weight, so no number of small things outweighs a person; then
        the longest chain and the newest.
        """
        quiet = self._quiet.get(len(self._tried))
        if quiet in self._allowed and quiet not in self._tried:
            self._tried.add(quiet)
            return quiet
        behind = self._needed_behind()
        heavy = self._heavy()
        seen = [behind[h][0] for h in self._tried]
        best, best_rank = None, None
        for at, h in enumerate(self._view.order):
            if h in self._tried or h not in self._allowed or not self._needed:
                continue
            needed, depth = behind[h]
            is_new = all((needed & heavy) - tried for tried in seen)
            counts = Counter(self._needed[n] for n in needed)
            rank = (is_new, *(counts[w] for w in range(len(TIERS) + 1)), depth, at)
            if best_rank is None or rank > best_rank:
                best, best_rank = h, rank
        if best is not None:
            self._tried.add(best)
        return best

    def _heavy(self) -> frozenset[str]:
        """The needed entries worth a trial of their own: musts, people and what they may do."""
        return frozenset(h for h, weight in self._needed.items() if weight <= HEAVY_WEIGHT)

    def _needed_behind(self) -> dict[str, tuple[frozenset[str], int]]:
        """Per stored entry: the needed entries that are it or an ancestor of it, and its depth."""
        behind: dict[str, tuple[frozenset[str], int]] = {}
        for start in self._parent_of:
            chain, at = [], start
            while at in self._parent_of and at not in behind:
                chain.append(at)
                at = self._parent_of[at]
            needed, depth = behind.get(at, (frozenset(), 0))
            for h in reversed(chain):
                needed = needed | {h} if h in self._needed else needed
                depth += 1
                behind[h] = (needed, depth)
        return behind
