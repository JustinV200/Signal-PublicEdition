"""Our work in progress would conflict with a member's, or with main.

Part of events/sources. Warnings are memory only in the WIP service, so only repos it has checked
(a key in `facts.warnings`) are compared with what was already reported.
"""

import hashlib

from signal_rooms.code.conflicts import ConflictWarning, warning_text
from signal_rooms.events.model import Found
from signal_rooms.events.sources.facts import RoomFacts
from signal_rooms.identity import fingerprint

MAIN = "main"  # the stored `other` for a conflict with the remote's main
_PATHS_HASH_CHARS = 16
_SHORT_CHARS = 9  # two fingerprint groups, for someone no longer in the log's lists


def conflict_rows(warnings: tuple[ConflictWarning, ...]) -> dict[str, tuple[str, ...]]:
    """One repo's warnings as the store keeps them: other -> paths."""
    return {warning.other or MAIN: warning.shared for warning in warnings}


def conflicts(facts: RoomFacts) -> list[Found]:
    """A `conflict` for a new other, or new paths with a known one."""
    keys = {
        fingerprint(bytes.fromhex(key)): key for key in {*facts.state.members, *facts.state.cutoffs}
    }

    def name(fp: str) -> str:
        return facts.name_of(keys[fp]) if fp in keys else fp[:_SHORT_CHARS]

    found = []
    for repo, warnings in facts.warnings.items():
        for warning in warnings:
            other = warning.other or MAIN
            known = facts.active_conflicts.get((repo, other))
            if known is not None and set(warning.shared) <= set(known):
                continue
            paths = "\n".join(warning.shared).encode("utf-8", "surrogatepass")
            digest = hashlib.sha256(paths).hexdigest()[:_PATHS_HASH_CHARS]
            data = {
                "repo": repo,
                "shared": list(warning.shared),
                "text": warning_text(warning, name),
                "with_main": warning.other is None,  # `who` is also null for an unknown member
            }
            key = f"conflict:{repo}:{other}:{facts.now}:{digest}"
            found.append(Found(key, "conflict", keys.get(warning.other or ""), facts.now, data))
    return found
