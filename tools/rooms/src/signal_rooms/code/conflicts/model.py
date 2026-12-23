"""Types for the WIP conflict checks: the error, one snapshot's side, and a warning."""

from dataclasses import dataclass


class ConflictError(RuntimeError):
    """Own WIP or main can't be checked (message in words)."""


@dataclass(frozen=True)
class WipSide:
    """One WIP snapshot: whose it is, its commit, and the paths it changed against its parent."""

    member: str  # fingerprint
    commit: str
    changed: frozenset[str]


@dataclass(frozen=True)
class ConflictWarning:
    """Our WIP would conflict with a peer's WIP, or with the remote's main, in `shared`.

    `repo` is `LinkedRepo.id`, `member` our own fingerprint, `other` the peer's fingerprint
    (None for main) and `shared` the sorted conflicted paths. Hashable, so a caller can dedupe
    by set difference against the previous run and emit only new or changed warnings.
    """

    repo: str
    member: str
    other: str | None
    shared: tuple[str, ...]
