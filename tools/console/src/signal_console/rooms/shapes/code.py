"""Code: linked repos, work in progress, overlap warnings and file shares waiting on you.

Part of rooms/shapes.
"""

from pathlib import PureWindowsPath
from typing import Any

from signal_console.rooms.shapes.fields import (
    LOCAL_PATH_CHARS,
    NAME_CHARS,
    PATH_CHARS,
    PATTERN_CHARS,
    REPO_ID_LENGTH,
    SHARE_ID_LENGTH,
    count,
    exact,
    exact_list,
    hex_or_none,
    is_on,
    iso,
    iso_or_none,
    kept,
    line,
    obj,
    one_of,
    page_words,
    strings,
    text_or_none,
)
from signal_console.rooms.shapes.people import (
    UNKNOWN_NAME,
    Named,
    key_short,
    maybe_named,
    named,
)

WARNING_KINDS = ("overlap", "conflict")
SHARE_REASONS = ("setting", "kept out of git", "filtered by git", "large", "many")


def _rules(raw: object) -> dict[str, list[str] | None] | None:
    """A repo's sharing rules exactly as they are, or None when any of them is unreadable.

    The page saves the whole set, so a changed or missing rule would start sharing something.
    """
    source = obj(raw)
    rules: dict[str, list[str] | None] = {}
    for ours, theirs, optional in (
        ("branches", "branches", True),
        ("folders", "folders", True),
        ("exclude", "exclude", False),
        ("builtinExclude", "builtin_exclude", False),
    ):
        value = source.get(theirs)
        rules[ours] = exact_list(value, PATTERN_CHARS)
        is_every = optional and theirs in source and value is None  # null: every branch / folder
        if rules[ours] is None and not is_every:
            return None
    return rules


def is_withdrawn(event: object) -> bool:
    """Whether a feed event is blanked: the room no longer accepts what it quotes.

    An odd `withdrawn` counts only when there is no text either.
    """
    data = obj(obj(event).get("data"))
    flag = data.get("withdrawn", False)
    return flag if isinstance(flag, bool) else not line(data.get("text"))


def with_main_of(kind: object, data: dict) -> bool | None:
    """A conflict's `with_main`; None from an older daemon and for any other kind."""
    flag = data.get("with_main") if kind == "conflict" else None
    return flag if isinstance(flag, bool) else None


def linked_repo(raw: object) -> dict[str, Any] | None:
    """LinkedRepo from a daemon repo, or None without its id, path or readable rules."""
    source = obj(raw)
    repo = hex_or_none(source.get("id"), REPO_ID_LENGTH)
    path = exact(source.get("path"), LOCAL_PATH_CHARS)
    rules = _rules(source.get("rules"))
    shared = obj(source.get("rules")).get("shared")
    if repo is None or path is None or rules is None:
        return None
    return {
        "id": repo,
        "name": line(PureWindowsPath(path).name, NAME_CHARS),  # splits on both kinds of slash
        "path": path,
        "remote": line(source.get("remote"), PATH_CHARS),
        "alsoLinkedBy": None,  # TODO: the daemon doesn't say who else linked it (Q21)
        "shared": shared if isinstance(shared, bool) else None,  # None: not known
        "rules": rules,
    }


def _repo_of(raw: dict) -> str | None:
    return hex_or_none(raw.get("repo"), REPO_ID_LENGTH)


def _mine(raw: dict) -> dict[str, Any] | None:
    repo = _repo_of(raw)
    if repo is None:
        return None
    return {
        "repo": repo,
        "at": iso_or_none(raw.get("at")),
        "nextAt": iso_or_none(raw.get("next_at")),
        "files": count(raw.get("files")),
        "skipped": page_words(raw.get("skipped"), "a file on this PC couldn't be read"),
    }


def _peer(raw: dict, names: dict[str, Named]) -> dict[str, Any] | None:
    repo, who = _repo_of(raw), maybe_named(raw.get("key"), names)
    if repo is None or who is None:
        return None
    return {
        "who": who,
        "repo": repo,
        "at": iso(raw.get("at")),
        "files": count(raw.get("files")),
        "ref": line(raw.get("ref")),
    }


def _intent(raw: dict, names: dict[str, Named]) -> dict[str, Any] | None:
    repo, who = _repo_of(raw), maybe_named(raw.get("key"), names)
    if repo is None or who is None:
        return None
    return {
        "who": who,
        "repo": repo,
        "branch": line(raw.get("branch")),
        "paths": strings(raw.get("paths")),
        "task": line(raw.get("task")),
        "since": iso(raw.get("since")),
    }


def code_work(raw: object, names: dict[str, Named]) -> dict[str, Any]:
    """CodePart's `work` from a /code/work reply (its warnings go through `code_warning`)."""
    source = obj(raw)
    return {
        "mine": kept(source.get("mine"), _mine),
        "peers": kept(source.get("peers"), _peer, names),
        "intents": kept(source.get("intents"), _intent, names),
    }


def _warned(key: object, names: dict[str, Named]) -> dict[str, str] | None:
    """Whom a warning is about; None means main, so an unreadable key must not give None.

    The page reads an empty key as None, hence the placeholder.
    """
    if key is None:
        return None
    if hex_or_none(key):
        return named(key, names)
    return {"key": "unknown", "name": UNKNOWN_NAME, "keyShort": "", "keyFull": ""}


def code_warning(raw: object, names: dict[str, Named]) -> dict[str, Any] | None:
    """CodeWarning from a /code/work warning, or None without its repo or a known kind."""
    source = obj(raw)
    repo, kind = _repo_of(source), one_of(source.get("kind"), WARNING_KINDS, None)
    if repo is None or kind is None:
        return None
    return {
        "kind": kind,
        "repo": repo,
        "branch": text_or_none(source.get("branch")),
        "who": _warned(source.get("who"), names),
        "paths": strings(source.get("paths")),
        "text": line(source.get("text")),
        "morePaths": is_on(source.get("truncated")),  # the list was cut (Amendment 21)
    }


def warning_of_event(event: object, names: dict[str, Named] | None = None) -> dict[str, Any] | None:
    """CodeWarning from an overlap or conflict feed event; its `who` is None for main.

    `names` are the room's members (`names_of`). None for a withdrawn one.
    """
    source = obj(event)
    data = obj(source.get("data"))
    if is_withdrawn(source):
        return None
    who, with_main = source.get("who"), with_main_of(source.get("kind"), data)
    if with_main is True:
        who = None
    elif with_main is False and who is None:
        who = ""  # someone who can't be looked up: not a key, and not main
    who_names: dict[str, Named] = {}
    if key := hex_or_none(source.get("who")):
        # The members list tells two equal short keys apart; the feed's own `who_key` is for
        # an author who isn't in it.
        name = line(source.get("who_name"), NAME_CHARS) or UNKNOWN_NAME
        who_names[key] = (names or {}).get(key) or Named(name, key_short(source.get("who_key")), "")
    return code_warning(
        {
            "kind": source.get("kind"),
            "repo": data.get("repo"),
            "who": who,
            "paths": data.get("shared"),
            "text": data.get("text"),
            "truncated": data.get("truncated"),
        },
        who_names,
    )


def waiting_share(raw: object) -> dict[str, Any] | None:
    """WaitingShare from a /code/share/pending row, or None without its id."""
    source = obj(raw)
    share = hex_or_none(source.get("id"), SHARE_ID_LENGTH)
    name = exact(source.get("name"), PATH_CHARS)  # both paths are what is being approved
    origin = exact(source.get("source"), LOCAL_PATH_CHARS)
    if share is None or name is None or origin is None:
        return None
    return {
        "id": share,
        "name": name,
        "source": origin,
        "repo": line(source.get("repo"), PATH_CHARS),
        "branch": line(source.get("branch")),
        "agent": line(source.get("agent"), NAME_CHARS),
        "size": count(source.get("size")),
        "why": one_of(source.get("why"), SHARE_REASONS, "unknown"),
        "askedAt": iso(source.get("asked_at")),
    }
