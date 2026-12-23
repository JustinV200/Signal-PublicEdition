"""What's left out, as one list that restic reads and our own walk matches the same way.

The part of restic's exclude-file syntax we use:

- a pattern without a separator matches a file or folder name anywhere;
- an absolute one matches that path and what's inside it, with `*` standing for one
  component's worth;
- `name/**/*.ext` matches a file of that ending anywhere below a folder called `name`;
- `!` keeps a path an earlier line dropped, with everything below it.

The line that comes last and hits a path, or any folder above it, decides.
"""

import fnmatch
import os
from collections.abc import Iterable
from pathlib import Path

from signal_backup.parts.markers import rebuilt_in
from signal_backup.parts.rules import Rules, escaped, is_literal

# Folders (and restic's name patterns match files too) that are rebuilt, never written by hand.
NAMES = (
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    ".hypothesis",
    ".gradle",
    ".venv",
    "~$*",  # open Office documents
    # A private job's worktree (tools/sessions): its text never leaves this PC.
    "private-s-" + "[0-9a-f]" * 8,
)
# Relative to the part's folder. These are what `backup sources --json` shows and fleet leaves
# behind too, so a rule that is only for the backup goes in lean/.
PART_PATTERNS = {
    "signal": (
        ".git",
        "tools/audiohub/models",
        "tools/browser/.profile",
        "tools/browser/.profile-jobs",
        "tools/browser/.profile-checker",
        "tools/whiteboard/.state/edge-profile",
        "tools/rooms/bin",
        "tools/rooms/sidecar/target",
        "tools/console/web/dist",
        "tools/rcs/.state/bin",
        "tools/*/.state/*.lock",
        # Private agents' records and data (tools/sessions).
        "tools/sessions/.state/private",
        "tools/sessions/.state/private-agents.json*",
        "tools/backup/.state/*",
        "!tools/backup/.state/staging",
    ),
    "claude": (".credentials.json", "ide", "cache", "telemetry", "shell-snapshots", "session-env"),
}
# The reason `backup status` gives for what `NAMES`, a marker or a pattern without its own drops.
REBUILT = "rebuilt"


def part_patterns(part_id: str, root: Path) -> list[str]:
    """The fixed absolute patterns of one part; none if its folder can't be written as one."""
    if not is_literal(root):
        return []
    found = []
    for pattern in PART_PATTERNS.get(part_id, ()):
        negation = "!" if pattern.startswith("!") else ""
        found.append(negation + str(root.joinpath(*pattern.removeprefix("!").split("/"))))
    return found


class Excludes:
    """The patterns of one snapshot.

    The file holds `first` (the lean rules), then `names`, then `patterns`, then whatever is
    added later. A later line wins, so anything after `first` overrides it.
    """

    def __init__(
        self,
        patterns: Iterable[str] = (),
        first: Iterable[tuple[str, str]] = (),
        names: Iterable[str] = NAMES,
    ) -> None:
        self._blocks: tuple[list[str], list[str]] = ([], [])
        self._rules = (Rules(), Rules())
        self._marked: dict[Path, tuple[Path, ...]] = {}
        self._kept: set[str] = set()
        for pattern, reason in first:
            self._append(0, pattern, reason)
        for pattern in (*names, *patterns):
            self.add(pattern)

    @property
    def patterns(self) -> list[str]:
        """Every line, in the order the file gets them."""
        return [*self._blocks[0], *self._blocks[1]]

    def _append(self, block: int, pattern: str, reason: str) -> None:
        self._blocks[block].append(pattern)
        self._rules[block].add(pattern, reason)

    def add(self, pattern: str, reason: str = REBUILT) -> None:
        """Add one pattern at the end; later ones win over earlier ones."""
        self._append(1, pattern, reason)

    def add_path(self, path: Path, reason: str = REBUILT) -> bool:
        """Leave out one absolute path. False if it can't be written, so it's backed up."""
        line = escaped(path)
        if line is not None:
            self.add(line, reason)
        return line is not None

    def keep_path(self, path: Path) -> None:
        """Keep one asked-for path that an earlier line drops; does nothing if it can't be
        written, so the run names it as missing.

        A folder's line goes before the names and the owner's excludes, so that keeping it
        doesn't bring back what those drop below it. A file's goes last.
        """
        line = escaped(path)
        if line is None:
            return
        is_folder = os.path.isdir(path) and not os.path.islink(path)
        self._append(0 if is_folder else 1, f"!{line}", REBUILT)

    def to_file(self, file: Path) -> None:
        """Write the list for restic's --exclude-file, which expands `$`.

        Raises:
            OSError: It couldn't be written.
        """
        lines = (pattern.replace("$", "$$") for pattern in self.patterns)
        text = "".join(f"{line}\n" for line in lines)
        file.write_text(text, encoding="utf-8", errors="surrogateescape")

    @classmethod
    def from_file(cls, file: Path) -> "Excludes":
        """Read a list `to_file` wrote, keeping its order.

        Raises:
            OSError: It couldn't be read.
        """
        lines = file.read_text(encoding="utf-8", errors="surrogateescape").split("\n")
        return cls((line.replace("$$", "$") for line in lines if line), names=())

    def _last_hit(self, path: Path, only_keeps: bool = False) -> tuple | None:
        """(rank, is_dropped, reason) of the last line that hits this very path, or with
        `only_keeps` the last `!` line that does; None if none does.
        """
        comps = Path(os.path.normcase(path)).parts
        for block in (1, 0):
            found = [
                rule
                for rule in self._rules[block].hits(comps, path.name)
                if rule[1] or not only_keeps
            ]
            if found:
                index, keep, reason, _ = max(found, key=lambda rule: rule[0])
                return (block, index), not keep, reason
        return None

    def why(self, path: Path) -> str | None:
        """The reason this very path is dropped, or None if it isn't.

        Drop lines of the folders above aren't looked at (a walk never gets there); their `!`
        lines are, since those keep everything below.
        """
        hit = self._last_hit(path)
        if hit is None or not hit[1]:
            return None
        for above in path.parents[:-1]:
            keep = self._last_hit(above, only_keeps=True)
            if keep is not None and keep[0] > hit[0]:
                return None
        return hit[2]

    def matches(self, path: Path) -> bool:
        """Whether a pattern drops this very path; see `why`."""
        return self.why(path) is not None

    def rejected_for(self, path: Path) -> str | None:
        """The reason `path` is dropped, itself or through a folder above it, else None."""
        hits = [self._last_hit(step) for step in (*reversed(path.parents[:-1]), path)]
        found = [hit for hit in hits if hit is not None]
        if not found:
            return None
        _, is_dropped, reason = max(found, key=lambda hit: hit[0])
        return reason if is_dropped else None

    def rejects(self, path: Path) -> bool:
        """Whether a pattern drops `path`, itself or a folder above it."""
        return self.rejected_for(path) is not None

    def keep_root(self, path: Path) -> None:
        """A folder that was asked for by itself: a marker in it doesn't leave it out."""
        self._kept.add(os.path.normcase(path))

    def left_in(self, folder: Path) -> tuple[Path, ...]:
        """What a marker in `folder` leaves out: nothing, the folder itself, or, where a
        virtualenv shares it with other things, just its site-packages.

        Nothing for a folder asked for by itself, one that can't be looked into (reading it
        then names it) or one git can't speak for. A folder git tracks files in is never left
        out.

        Raises:
            BackupError: git couldn't be run.
        """
        if os.path.normcase(folder) in self._kept:
            return ()
        if folder not in self._marked:
            try:
                self._marked[folder] = rebuilt_in(folder)
            except OSError:
                self._marked[folder] = ()
        return self._marked[folder]

    def is_rebuilt(self, path: Path, checkout: Path) -> bool:
        """Whether something below `checkout` on the way to `path` is remade by a program:
        a virtualenv, a cache, node_modules, an Office lock file. So is what a walk already
        left out for a marker, also one in `checkout` itself.

        Raises:
            BackupError: git couldn't be run.
        """
        marked = {found for left in self._marked.values() for found in left}
        if any(step in marked for step in (path, *path.parents)):
            return True
        below = [path, *path.parents]
        below = below[: below.index(checkout)] if checkout in below else []
        names = [os.path.normcase(name) for name in NAMES]
        left = {found for step in below if step.is_dir() for found in self.left_in(step)}
        return any(
            step in left
            or any(fnmatch.fnmatchcase(os.path.normcase(step.name), name) for name in names)
            for step in below
        )
