"""Making a pin, and checking a model against it before it runs."""

import asyncio
from collections.abc import Collection
from datetime import date

from claude_sessions.models.abliterated import Pin, has_telling_word, is_abliterated
from claude_sessions.models.choices import ModelChoices
from claude_sessions.models.pins.disguised import DISGUISED_WORDS, refuse_disguised
from claude_sessions.models.pins.found import CANT_CHECK_WORDS, CantCheck, Found
from claude_sessions.models.pins.hashing import sha256_of
from claude_sessions.models.pins.locate import locate
from claude_sessions.models.ref import ModelRef, Source, parse_ref
from claude_sessions.models.rules import NOT_PINNED_WORDS

CHANGED_WORDS = "This model's file changed since you approved it. Check it and pin it again."
NAME_SEPARATORS = "-_:"
# Hashes found good since the daemon started: (file, size, mtime_ns) to sha256, so a file
# that was only touched is hashed once.
_verified: dict[tuple[str, int, int], str] = {}


async def require_pinned(ref: ModelRef, choices: ModelChoices) -> None:
    """Check `ref`'s file before anything is started or stopped for it.

    Awaited by the local profile's prepare(), and by every move before it stops the old
    agent. A normal model is never hashed: only its paths and digest are looked at.

    Raises:
        CantCheck: An abliterated model has no pin, its file can't be checked or isn't the
            pinned one; or a normal name turns out to hold an abliterated file.
    """
    if ref.source is not Source.LOCAL or ref.model is None:
        return
    settings = choices.abliterated
    url = choices.local.base_url
    if not is_abliterated(ref, settings.marked):
        await refuse_disguised(url, ref.model, settings)
        return
    pin = settings.pins.get(ref.stored)
    if pin is None:
        raise CantCheck(NOT_PINNED_WORDS)
    found = await asyncio.to_thread(locate, url, ref.model)
    await _compare(found, pin)


async def build_pin(ref: ModelRef, choices: ModelChoices, listed: Collection[str]) -> dict:
    """The pin the owner is asked to approve, in the settings file's shape. Hashes the files.

    Args:
        ref: A local model.
        choices: The settings.
        listed: The server's model ids, among which the normal version is looked for.

    Raises:
        CantCheck: The model isn't abliterated or its file can't be checked.
    """
    marked = choices.abliterated.marked
    found = await asyncio.to_thread(locate, choices.local.base_url, ref.model)
    if not is_abliterated(ref, marked):
        raise CantCheck(DISGUISED_WORDS if has_telling_word(found.path) else CANT_CHECK_WORDS)
    files = []
    for name in found.names:
        file = found.folder / name
        stat = file.stat()
        files.append(
            {
                "path": name,
                "size": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
                "sha256": await sha256_of(file),
            }
        )
    return {
        "server": found.server,
        "uploader": found.uploader or "",
        "format": found.format,
        "normal": normal_of(ref.model, listed, marked),
        "files": files,
        "digest": found.digest,
        "pinned_on": date.today().isoformat(),
    }


def normal_of(model_id: str, listed: Collection[str], marked: Collection[str]) -> str | None:
    """The listed normal model this one's name starts with, the longest; None when none."""
    found = [
        other
        for other in listed
        if any(model_id.startswith(other + separator) for separator in NAME_SEPARATORS)
        and not is_abliterated(parse_ref(f"local/{other}"), marked)
    ]
    return f"local/{max(found, key=len)}" if found else None


async def _compare(found: Found, pin: Pin) -> None:
    """
    Raises:
        CantCheck: What is there now isn't what was pinned.
    """
    if found.server != pin.server or found.format != pin.format:
        raise CantCheck(CHANGED_WORDS)
    if found.server == "ollama":
        if found.digest != pin.digest:
            raise CantCheck(CHANGED_WORDS)
        return
    pinned = {file.path: file for file in pin.files}
    if set(found.names) != set(pinned):
        raise CantCheck(CHANGED_WORDS)
    for name, approved in pinned.items():
        file = found.folder / name
        stat = file.stat()
        if stat.st_size != approved.size:
            raise CantCheck(CHANGED_WORDS)
        if stat.st_mtime_ns == approved.mtime_ns:
            continue
        key = (str(file), stat.st_size, stat.st_mtime_ns)
        sha = _verified.get(key) or await sha256_of(file)
        if sha != approved.sha256:
            raise CantCheck(CHANGED_WORDS)
        _verified[key] = sha
