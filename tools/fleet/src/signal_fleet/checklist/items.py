"""The checklist: what the owner still does by hand on the new PC, and its file.

checklist.json: {"v":1,"migration","items":[{"id","words","command","done","holds"}]}.
`holds` names the tool a line keeps off.
"""

import json
from dataclasses import asdict, dataclass, replace

from signal_fleet.errors import Refused
from signal_fleet.move import Note
from signal_fleet.paths import FleetPaths, save_json

SETUP_ID = "setup"
# Said of every move: nothing on either PC can tell whether they were used.
_ALWAYS = (
    ("again:spotify", "audiohub: connect Spotify again, if you use it"),
    ("again:phones", "console: pair your phone again, if you had one paired"),
    ("again:full-auto", "sessions: turn full auto on again, if you want it"),
    ("again:commands", "scheduler: allow its command actions again, if it has any"),
)


@dataclass(frozen=True)
class Item:
    """One line."""

    id: str
    words: str
    command: str | None
    done: bool
    holds: str | None


@dataclass(frozen=True)
class Found:
    """Everything the lines are made of."""

    old: str
    platform: str  # this PC's sys.platform
    left_behind: tuple[tuple[str, str, str], ...]  # (tool, file, "own" or "path")
    old_lines: tuple[Note, ...]  # the listing's notes
    named: tuple[Note, ...]  # what placing here left or changed
    sites: dict[str, list[str]]  # job sites: "pending", "unopened", "skipped"
    still_off: tuple[str, ...]  # tasks on here before this PC's last move that stay off


def load(paths: FleetPaths) -> list[Item]:
    """The saved lines; empty when there's no checklist.

    Raises:
        Refused: the file can't be read.
    """
    try:
        data = json.loads(paths.checklist.read_text(encoding="utf-8"))
        return [Item(**item) for item in data["items"]]
    except FileNotFoundError:
        return []
    except (OSError, ValueError, KeyError, TypeError):
        raise Refused(f"{paths.checklist} can't be read") from None


def _migration(paths: FleetPaths) -> str:
    """Which move the saved checklist is of."""
    try:
        return str(json.loads(paths.checklist.read_text(encoding="utf-8"))["migration"])
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def save(paths: FleetPaths, items: list[Item], migration: str | None = None) -> None:
    """Write the checklist; without `migration` it stays of the same move."""
    migration = _migration(paths) if migration is None else migration
    lines = [asdict(item) for item in items]
    save_json(paths.checklist, {"v": 1, "migration": migration, "items": lines})


def _config_line(old: str, tool: str, rel: str, reason: str) -> Item:
    kept = f"tools/fleet/.state/from-old-pc/{rel}"
    if reason == "own":
        words = (
            f"{tool}: this PC already has its own {rel}. Compare it with `{kept}` and copy "
            "what you want"
        )
    else:
        words = (
            f"{tool}: its settings name folders on {old}, and this PC has none yet. Copy "
            f"`{kept}` to `{rel}` and change those paths"
        )
    words = f"{words}. {tool} stays off until this is ticked"
    return Item(f"config:{rel}", words, None, False, tool)


def _site_lines(old: str, sites: dict[str, list[str]]) -> list[Item]:
    why = {
        "pending": f"may be a real sign-up; its password is only on {old}",
        "unopened": f"its password couldn't be carried over and is only on {old}",
        "skipped": f"you left it out of the vault; its password is only on {old}",
    }
    return [
        Item(f"site:{site}", f"Job site {site}: {words}", None, False, None)
        for kind, words in why.items()
        for site in sites.get(kind, ())
    ]


def _plain(notes) -> list[Item]:
    return [Item(note.id, note.words, note.command, False, None) for note in notes]


def build(found: Found) -> list[Item]:
    """The lines in their order: what keeps a tool off first."""
    items = [_config_line(found.old, *config) for config in found.left_behind]
    if items:
        command = ".\\setup.cmd" if found.platform == "win32" else "./setup.sh"
        words = "Run setup again with the earlier picks ticked"
        items.append(Item(SETUP_ID, words, command, False, None))

    def group(*prefixes: str) -> list[Item]:
        return _plain(note for note in found.old_lines if note.id.startswith(prefixes))

    items += group("reenter:", "vault:")
    items += [Item(key, words, None, False, None) for key, words in _ALWAYS]
    items += _site_lines(found.old, found.sites) + group("jobs:")
    items += group("unknown:") + group("token")
    words = (
        f"On {found.old}, close Claude Remote Control if it is running, or log out of Claude "
        "there, so that it can't work in the old copy"
    )
    items.append(Item("remote-control", words, None, False, None))
    items += [
        Item(f"off:{name}", f"`{name}` was on here before this PC's last move and is still off",
             None, False, None)
        for name in found.still_off
    ]  # fmt: skip
    handled = ("reenter:", "vault:", "jobs:", "unknown:", "token")
    items += _plain(note for note in found.old_lines if not note.id.startswith(handled))
    items += _plain(found.named)
    return list({item.id: item for item in items}.values())


def rewrite(paths: FleetPaths, items: list[Item], migration: str) -> None:
    """Save `items`. A rerun of the same move keeps its ticks; a later move starts unticked."""
    same = _migration(paths) == migration
    done = {item.id for item in load(paths) if item.done} if same else set()
    save(paths, [replace(item, done=item.id in done) for item in items], migration)
