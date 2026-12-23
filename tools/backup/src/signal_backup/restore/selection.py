"""What one restore takes out of the chosen snapshot, shared by the restore and its dry run."""

from dataclasses import dataclass

from signal_backup.engine import Entry
from signal_backup.errors import RestoreRefused
from signal_backup.restore import rooms
from signal_backup.restore.choose import Chosen, in_snapshot


@dataclass(frozen=True)
class Selection:
    """The snapshot's listing, the chosen parts, `--path` and the rooms policy."""

    chosen: Chosen
    listing: dict[str, Entry]
    parts: list[dict]
    path: str
    policy: str

    @property
    def trees(self) -> list[dict]:
        """The chosen tree and file parts."""
        return [part for part in self.parts if part["kind"] != "git"]

    @property
    def repos(self) -> list[dict]:
        """The chosen git parts; `--path` is about files of the others."""
        return [] if self.path else [p for p in self.parts if p["kind"] == "git"]

    def is_dropped(self, part: dict, rel: str) -> bool:
        """Whether the rooms rules leave `rel` of this part out."""
        source = join(part["snapshot_path"], rel)
        return rooms.is_dropped(self.policy, part["id"], rel, source)

    def databases(self, part: dict) -> list[tuple[str, str]]:
        """(path within the part, staged copy's path) of each database wanted from `part`."""
        found = []
        for database in self.chosen.manifest["databases"]:
            rel = database["rel"]
            if database["part"] == part["id"] and is_under(rel, self.path):
                copy = f"{self.chosen.staging}/db/{folder_name(part['id'])}/{rel}"
                if copy in self.listing and not self.is_dropped(part, rel):
                    found.append((rel, copy))
        return found

    def inner(self, folder: str) -> list[str]:
        """The tree and file parts below `folder`, relative to it, all of them."""
        prefix = folder.casefold() + "/"
        return [
            path[len(prefix) :]
            for path in (
                p["snapshot_path"] for p in self.chosen.manifest["parts"] if p["kind"] != "git"
            )
            if path.casefold().startswith(prefix)
        ]

    def covering_part(self, native: str) -> str:
        """The id of the tree part that already holds the checkout at `native`, or ""."""
        folder = in_snapshot(native).casefold()
        for part in self.chosen.manifest["parts"]:
            if part["kind"] == "tree" and is_under(folder, part["snapshot_path"].casefold()):
                return part["id"]
        return ""


def folder_name(part_id: str) -> str:
    """The part's folder in a restore."""
    return part_id.replace(":", "-")


def join(base: str, rel: str) -> str:
    """`rel` below `base`, either of which may be ""."""
    return f"{base}/{rel}" if base and rel else base or rel


def is_under(path: str, folder: str) -> bool:
    """Whether `path` is `folder` or below it; every path is under ""."""
    return not folder or path == folder or path.startswith(folder + "/")


def clean_path(value: str | None) -> str:
    """`--path` with "/" separators.

    Raises:
        RestoreRefused: It isn't a path within a part.
    """
    path = (value or "").replace("\\", "/").strip("/")
    pieces = path.split("/")
    if ".." in pieces or "." in pieces or (path and (":" in path or (value or "")[0] in "\\/")):
        raise RestoreRefused("--path is a path inside a part, such as life/areas")
    return path
