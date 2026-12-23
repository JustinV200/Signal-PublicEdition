"""Model ceiling: the highest model Signal's agents may use, and the clamp on every Claude start.

This exact file is copied into every Signal tool that starts Claude (tools stay standalone, so
there is no shared package); agentguard's tests/test_model_ceiling.py checks the copies match.
The owner sets the ceiling on the console (Settings > Models, "Highest model agents may use"),
which writes it atomically to tools/console/.state/model-ceiling.json in the main checkout:
{"version": 1, "highest": "haiku" | "sonnet" | "opus" | "fable" | null}. No file, or null,
means no limit. Tiers follow refdocs/model-ranking.md's fixed Claude order:
Haiku < Sonnet < Opus < Fable.
"""

import json
import time
from dataclasses import dataclass
from pathlib import Path

TIERS = {"haiku": 1, "sonnet": 2, "opus": 3, "fable": 4}
# Matched as substrings, so "opus[1m]", "opusplan" and "claude-opus-5-5" are all opus.
# Mythos sits in Fable's tier (refdocs/model-ranking.md).
FAMILY_TIERS = (("haiku", 1), ("sonnet", 2), ("opus", 3), ("fable", 4), ("mythos", 4))
# "default", "best", no model or an unknown name could be the strongest model.
TOP_TIER = 4
# Values that name no model: Claude Code picks.
NO_MODEL_VALUES = ("", "default")
# A ceiling file that exists but can't be read, or holds an unknown value, caps here.
UNREADABLE_CEILING = "sonnet"
CEILING_PARTS = ("tools", "console", ".state", "model-ceiling.json")
GIT_FILE_PREFIX = "gitdir:"
# Windows refuses a read while the console's atomic replace is in flight: retry briefly.
READ_ATTEMPTS = 3
READ_RETRY_S = 0.05


@dataclass(frozen=True)
class Capped:
    """The model to start Claude with, and what the clamp changed.

    Attributes:
        model: The alias or id to pass, or None to name no model (Claude Code picks).
        words: e.g. "asked for opus, capped at sonnet"; None when nothing changed.
    """

    model: str | None
    words: str | None


def model_tier(model: str | None) -> int:
    """The tier of an alias or id: 1 (Haiku) to 4 (Fable); TOP_TIER for default or unknown."""
    name = (model or "").strip().lower()
    for family, tier in FAMILY_TIERS:
        if family in name:
            return tier
    return TOP_TIER


def clamp_model(asked: str | None, ceiling: str | None) -> Capped:
    """Cap `asked` at `ceiling` (a TIERS key, or None for no limit).

    "default" or empty becomes None (name no model). Over the ceiling, the ceiling alias is
    returned with words saying so; otherwise the asked model is returned unchanged.
    """
    named: str | None = (asked or "").strip()
    if named.lower() in NO_MODEL_VALUES:
        named = None
    if ceiling is None or model_tier(named) <= TIERS[ceiling]:
        return Capped(named, None)
    return Capped(ceiling, f"asked for {named or 'the default model'}, capped at {ceiling}")


def read_ceiling(path: Path | None) -> str | None:
    """The ceiling alias in `path`, or None for no limit (no path, or no file).

    Fails closed: an unreadable file, bad JSON or an unknown value gives UNREADABLE_CEILING.
    """
    if path is None:
        return None
    try:
        data = json.loads(_read_bytes(path))
    except FileNotFoundError:
        return None
    except (OSError, ValueError, RecursionError):  # deep nesting overflows the parser
        return UNREADABLE_CEILING
    highest = data.get("highest", UNREADABLE_CEILING) if isinstance(data, dict) else ""
    if highest is None:
        return None
    name = highest.strip().lower() if isinstance(highest, str) else ""
    return name if name in TIERS else UNREADABLE_CEILING


def _read_bytes(path: Path) -> bytes:
    """The file's bytes, retrying a PermissionError (a replace in flight on Windows)."""
    for _ in range(READ_ATTEMPTS - 1):
        try:
            return path.read_bytes()
        except PermissionError:
            time.sleep(READ_RETRY_S)
    return path.read_bytes()


def main_checkout(start: Path) -> Path | None:
    """The main git checkout holding `start`, through a linked worktree's `.git` file.

    Walks `start` and its parents to the first `.git`: a folder means that folder is the
    checkout; a file reading `gitdir: <main>/.git/worktrees/<name>` gives <main>. None
    outside git or for any other layout.
    """
    for folder in (start, *start.parents):
        git = folder / ".git"
        if git.is_dir():
            return folder
        if git.is_file():
            return _main_from_git_file(git)
    return None


def _main_from_git_file(git_file: Path) -> Path | None:
    """<main> from a worktree's `.git` file, or None when it isn't that layout."""
    try:
        text = git_file.read_text(encoding="utf-8").strip()
        if not text.startswith(GIT_FILE_PREFIX):
            return None
        # The path may be relative to the folder holding the .git file.
        gitdir = (git_file.parent / text[len(GIT_FILE_PREFIX) :].strip()).resolve()
    except (OSError, ValueError):  # unreadable, not UTF-8, or a NUL in the path
        return None
    if gitdir.parent.name != "worktrees" or gitdir.parent.parent.name != ".git":
        return None
    return gitdir.parents[2]


def ceiling_file_for(start: Path) -> Path | None:
    """The ceiling file of the main checkout holding `start`; None outside git.

    TODO: a copy of Signal that isn't a git checkout has no ceiling; find the root another
    way (e.g. the first parent with tools/console) if the public edition ships as a zip.
    """
    main = main_checkout(start.resolve())
    return main.joinpath(*CEILING_PARTS) if main else None


def cap_model(asked: str | None, ceiling_file: Path | None) -> Capped:
    """Read the ceiling from `ceiling_file` and cap `asked` at it (see clamp_model)."""
    return clamp_model(asked, read_ceiling(ceiling_file))
