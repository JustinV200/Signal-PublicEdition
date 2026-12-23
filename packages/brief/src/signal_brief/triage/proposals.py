"""Read the model's answer and keep only the proposals the code allows.

The model's text is untrusted: it is parsed as JSON, and every ref must belong to the pool
the code built (eligible, unprotected waits). Each ref is used once, merges and the refs
touched are capped, and a stale mark needs a wait untouched for a week. Nothing the model
wrote is echoed back (not in `error`, not in logs), so a bad answer costs only a count.

The one accepted shape:
    {"merge": [{"refs": ["W12", "W40"], "title_from": "W40"}], "stale": ["W7"]}
"""

import json
from dataclasses import dataclass
from datetime import datetime, timedelta

from signal_brief.log import Entry
from signal_brief.upkeep import MergeGroup

MAX_MODEL_MERGES = 10
MAX_MODEL_MERGE_REFS = 5
MAX_MODEL_REFS = 20  # refs touched by the model's proposals, in total
MODEL_STALE_MIN_DAYS = 7  # the model may only mark waits untouched this long
NOT_JSON = "the model's answer wasn't a JSON object"


@dataclass(frozen=True)
class Proposals:
    """The proposals that passed the checks, and how many didn't.

    Attributes:
        merges: Allowed merge groups.
        stale: Refs allowed to be marked stale.
        refused: Merge groups or stale refs dropped by the checks.
        error: "" or words, e.g. "the model's answer wasn't a JSON object".
    """

    merges: tuple[MergeGroup, ...]
    stale: tuple[str, ...]
    refused: int
    error: str


def parse_proposals(text: str, pool: list[Entry], now: datetime) -> Proposals:
    """Read the model's answer and keep only proposals the code allows. Never raises."""
    try:
        answer = json.loads(text[text.find("{") : text.rfind("}") + 1])
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        return Proposals((), (), 0, NOT_JSON)
    checker = _Checker({e.ref.upper(): e for e in pool}, now)
    checker.read_merges(answer.get("merge", []))
    checker.read_stale(answer.get("stale", []))
    return Proposals(tuple(checker.merges), tuple(checker.stale), checker.refused, "")


class _Checker:
    """Accepts proposals one at a time, tracking which refs are used and what was refused."""

    def __init__(self, pool: dict[str, Entry], now: datetime) -> None:
        self.pool = pool
        self.now = now
        self.used: set[str] = set()
        self.merges: list[MergeGroup] = []
        self.stale: list[str] = []
        self.refused = 0

    def read_merges(self, items: object) -> None:
        if not isinstance(items, list):
            self.refused += 1
            return
        for index, item in enumerate(items):
            group = self._merge(item) if index < MAX_MODEL_MERGES else None
            if group is None:
                self.refused += 1
            else:
                self.merges.append(group)

    def read_stale(self, items: object) -> None:
        if not isinstance(items, list):
            self.refused += 1
            return
        min_age = timedelta(days=MODEL_STALE_MIN_DAYS)
        for item in items:
            found = self._usable([item])
            if found is None or self.now - found[0].at < min_age:
                self.refused += 1
                continue
            self.used.add(found[0].ref.upper())
            self.stale.append(found[0].ref)

    def _merge(self, item: object) -> MergeGroup | None:
        refs = item.get("refs") if isinstance(item, dict) else None
        if not isinstance(refs, list) or not 2 <= len(refs) <= MAX_MODEL_MERGE_REFS:
            return None
        members = self._usable(refs)
        if members is None or len({e.ref for e in members}) != len(members):
            return None
        title_from = item.get("title_from")
        if title_from is None:
            chosen = max(members, key=lambda e: e.seq)
        else:
            chosen = next((e for e in members if _same(title_from, e.ref)), None)
        if chosen is None:
            return None
        self.used.update(e.ref.upper() for e in members)
        return MergeGroup(tuple(e.ref for e in members), chosen.ref)

    def _usable(self, refs: list[object]) -> list[Entry] | None:
        """The pool entries for `refs`, or None if one is not in the pool, used, or over budget."""
        if len(self.used) + len(refs) > MAX_MODEL_REFS:
            return None
        found = [self.pool.get(ref.upper()) if isinstance(ref, str) else None for ref in refs]
        if any(e is None or e.ref.upper() in self.used for e in found):
            return None
        return [e for e in found if e is not None]


def _same(ref: object, other: str) -> bool:
    return isinstance(ref, str) and ref.upper() == other.upper()
