"""Finds "case twins": names for one editable path that differ only in ASCII case.

On Linux inbox.md and INBOX.MD can both exist. Claude Code's Edit(/inbox.md) rule can
create the second one, and the guard, which compares paths ignoring case (paths.py),
would fold the two into one and never check it. guard.py undoes the extra ones.
"""

from collections.abc import Iterable

from mail_digest.kb.paths import fold_case, is_covered


def case_twins(files: Iterable[str], editable: tuple[str, ...]) -> set[str]:
    """The extra names of editable paths that one snapshot holds under several cases.

    files: one snapshot's paths. Never merge two snapshots: a rename that only changed
    case would look like two names. For each editable (or under-editable) path with
    more than one name, every name but one is returned. The one kept is the exact
    editable path if it's there, else the first in sort order.
    """
    names_by_key: dict[str, list[str]] = {}
    for name in files:
        if is_covered(name, editable):
            names_by_key.setdefault(fold_case(name), []).append(name)
    twins = set()
    for names in names_by_key.values():
        if len(names) > 1:
            kept = next((name for name in names if name in editable), min(names))
            twins.update(name for name in names if name != kept)
    return twins
