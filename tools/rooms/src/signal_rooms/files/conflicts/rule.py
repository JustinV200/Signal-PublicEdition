"""Which version of one path wins, and which others still have to be kept.

Part of files/conflicts. Pure: the answer never depends on input order, so every install agrees.
A head is a version that no other version at the path names in its base.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from signal_rooms.files.version import FileVersion

# (ts, inverse item hash): the lower hash wins a tie.
Rank = tuple[float, tuple[int, ...]]
_LOWEST: Rank = (float("-inf"), ())


@dataclass(frozen=True)
class Settled:
    """One path's result: `current` wins; `losers` are the content heads that need a copy."""

    current: FileVersion
    heads: tuple[FileVersion, ...]
    losers: tuple[FileVersion, ...]


def _inverse(item: str) -> tuple[int, ...]:
    return tuple(-ord(char) for char in item)


def _content(version: FileVersion) -> tuple[str | None, int]:
    return version.sha256, version.size


def _ranks(versions: Sequence[FileVersion]) -> dict[str, Rank]:
    """A content version ranks as the highest of itself and what it replaced; a delete ranks only
    as what it replaced. A loop, not recursion: an edit chain can be thousands long."""
    by_item = {version.item: version for version in versions}
    ranks: dict[str, Rank] = {}
    for version in versions:
        stack = [version]
        while stack:
            top = stack[-1]
            bases = [by_item[item] for item in top.base if item in by_item]
            if pending := [base for base in bases if base.item not in ranks]:
                stack.extend(pending)
                continue
            own = _LOWEST if top.deleted else (top.ts, _inverse(top.item))
            ranks[top.item] = max([own, *(ranks[base.item] for base in bases)])
            stack.pop()
    return ranks


def settle(versions: Sequence[FileVersion]) -> Settled:
    """The result for the versions of one path (at least one). A base naming an unknown item or
    another path's version is ignored."""
    ranks = _ranks(versions)
    replaced = {item for version in versions for item in version.base}
    heads = sorted(
        (version for version in versions if version.item not in replaced),
        key=lambda v: (ranks[v.item], not v.deleted, v.ts, _inverse(v.item)),
        reverse=True,
    )
    listed = {_content(heads[0])}
    losers = []
    for head in heads[1:]:
        if not head.deleted and _content(head) not in listed:
            listed.add(_content(head))
            losers.append(head)
    return Settled(heads[0], tuple(heads), tuple(losers))
