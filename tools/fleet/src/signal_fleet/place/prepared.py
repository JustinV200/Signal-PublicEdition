"""What `prepare` decided, saved so that placing can follow it after a restart."""

import json
from dataclasses import dataclass

from signal_fleet.link.wire import decode, encode
from signal_fleet.move import Note, RepoInfo
from signal_fleet.paths import save_json
from signal_fleet.payload import Staging

_FILE = "plan.json"


@dataclass(frozen=True)
class Step:
    """One file to put in place. `blob` is relative to the staging folder."""

    key: str
    part: str
    rel: str
    target: str
    blob: str
    sha256: str
    mode: int
    mtime_ns: int
    keep_old: bool  # False only for fleet's own file, which is replaced


@dataclass(frozen=True)
class RepoPlan:
    """One repository, its checkouts already named with this PC's paths."""

    repo: RepoInfo
    bundle: int
    target: str


@dataclass(frozen=True)
class Prepared:
    """The plan of the placing.

    `problems` are lasting: the move can't go on. `named` are checklist lines. `left_behind`
    holds (tool, rel, reason) for each config kept aside, whose tool stays off. `checks` holds
    (file, key, path) of translated paths, looked for once everything is placed.
    """

    problems: tuple[str, ...]
    named: tuple[Note, ...]
    left_behind: tuple[tuple[str, str, str], ...]
    checks: tuple[tuple[str, str, str], ...]
    env_added: int
    steps: tuple[Step, ...]
    repos: tuple[RepoPlan, ...]


def save_prepared(staging: Staging, prepared: Prepared) -> None:
    """Keep the plan in the staging folder."""
    save_json(staging.root / _FILE, encode(prepared))


def load_prepared(staging: Staging) -> Prepared:
    """The plan `prepare` saved.

    Raises:
        OSError: there is none.
    """
    return decode(Prepared, json.loads((staging.root / _FILE).read_text(encoding="utf-8")))
