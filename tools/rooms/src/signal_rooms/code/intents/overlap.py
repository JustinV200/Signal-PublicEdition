"""The overlap check: plain path-prefix matching between a new intent and the active ones."""

from collections.abc import Callable, Iterable

from signal_rooms.code.intents.model import Intent, OverlapWarning
from signal_rooms.code.repos import path_segments

MAX_SHOWN_PATHS = 10

# An intent's paths ready to compare: (matching form, display form). The matching form ends each
# segment with "/", so one path contains another exactly when it is a string prefix of it.
IndexedPaths = list[tuple[str, str]]


def index_paths(paths: Iterable[str]) -> IndexedPaths:
    """`paths` with their matching form, so repeated comparing works it out only once."""
    pairs = ((path_segments(path), path) for path in paths)
    # Parsed paths always have segments; this only guards hand-built intents.
    return [("/".join(segments) + "/", path) for segments, path in pairs if segments is not None]


def shared_paths(first: IndexedPaths, second: IndexedPaths) -> tuple[str, ...]:
    """The more specific path of each overlapping pair, sorted and unique.

    Two paths overlap when one is the other or a parent folder of it, whole segments only.
    For equal paths `second`'s display form is kept.
    """
    ours = tuple(form for form, _ in first)
    theirs = tuple(form for form, _ in second)
    shared = {path for form, path in second if form.startswith(ours)}
    shared |= {path for form, path in first if form.startswith(theirs) and form not in theirs}
    return tuple(sorted(shared))


def overlaps(new: Intent, active: Iterable[Intent]) -> list[OverlapWarning]:
    """One warning per other member's active intent on the same repo and branch that shares paths.

    Skips the same author and the same item. Sorted by the other intent's (ts, hash).
    """
    warnings = []
    for other in active:
        if other.author == new.author or other.hash == new.hash:
            continue
        if other.repo != new.repo or other.branch != new.branch:
            continue
        shared = shared_paths(index_paths(new.paths), index_paths(other.paths))
        if shared:
            warnings.append(OverlapWarning(new, other, shared))
    return sorted(warnings, key=lambda warning: (warning.other.ts, warning.other.hash))


def warning_text(warning: OverlapWarning, name_of: Callable[[str], str]) -> str:
    """One line naming both members and the shared paths (at most 10, then "and N more").

    The task text is left out: it is untrusted. `name_of` maps an author key to a display name.
    """
    shown = warning.shared[:MAX_SHOWN_PATHS]
    rest = len(warning.shared) - len(shown)
    paths = ", ".join(shown) + (f" and {rest} more" if rest else "")
    return (
        f"Overlap in {warning.new.repo} on {warning.new.branch}: "
        f"{name_of(warning.new.author)} and {name_of(warning.other.author)} both touch {paths}"
    )
