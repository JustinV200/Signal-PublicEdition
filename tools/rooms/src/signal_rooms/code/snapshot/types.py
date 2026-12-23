"""The result types of the snapshot builder."""

from dataclasses import dataclass

# Why a build is skipped (not an error): nothing to publish right now.
SKIP_REASONS = (
    "sharing off",
    "branch not shared",
    "no commits yet",
    "unchanged",
    "nothing to share",
)


@dataclass(frozen=True)
class FilteredTree:
    """The filtered tree on its base: `base` is the merge-base, `branch` is "" if detached.

    `hidden` holds `path_key` keys. Those paths are at their HEAD version in the tree (base, if
    a rule excludes them); a reader of the member's current code drops them entirely.
    `held_back` says something of the member's was kept out.
    """

    tree: str
    base: str
    branch: str
    hidden: frozenset[str] = frozenset()
    held_back: bool = False


@dataclass(frozen=True)
class Snapshot:
    """A written snapshot: `commit` (one parent: `base`) is stored in `ref`."""

    commit: str
    base: str
    tree: str
    ref: str
    branch: str


@dataclass(frozen=True)
class Skipped:
    """Nothing was written; `reason` is one of SKIP_REASONS."""

    reason: str
