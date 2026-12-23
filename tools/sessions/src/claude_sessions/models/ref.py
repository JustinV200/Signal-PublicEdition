"""Model references: which source a model string names, and the model's own name there.

A record stores one string: a bare name for Claude ("opus"), else "codex/<id>" or
"local/<id>". Also home of ModelRefused (rules.py hands it on), so that this file and
rules.py don't import each other.
"""

import re
from dataclasses import dataclass
from enum import StrEnum

# Ids of the other sources reach command lines and config files, so their shape is checked.
OTHER_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@-]{0,127}")  # "@": an LM Studio variant.
# llama.cpp names a model by its file's absolute path, which has to be sent back as it is.
# Printable ASCII only (spaces inside too), so nothing unseen or look-alike gets in.
PATH_ID = re.compile(r"(?:/|\\\\|[A-Za-z]:[\\/])[ -~]*")
MAX_PATH_ID = 512
# The longest model string an op takes: a path id behind its source's prefix.
MAX_MODEL_CHARS = len("local/") + MAX_PATH_ID
# Every character a real model name uses, in any source. An allow list, so no invisible or
# look-alike character can hide a prefix or pose as part of a name.
NAME_CHARS = re.compile(r"[A-Za-z0-9._:/@+\[\]-]*")
MAX_NAME = 200  # Room for a cloud provider's full ARN.


class ModelRefused(ValueError):
    """The model can't be used; str() is the sentence the owner sees."""


class Source(StrEnum):
    """Where a model runs."""

    CLAUDE = "claude"
    CODEX = "codex"
    LOCAL = "local"

    @property
    def title(self) -> str:
        """The source's name in a sentence: "Claude", "Codex" or "Local"."""
        return self.value.capitalize()


@dataclass(frozen=True)
class ModelRef:
    """One model of one source.

    Attributes:
        source: Who runs it.
        model: Its name there, or None for the source's own default (Claude only).
    """

    source: Source
    model: str | None

    @property
    def stored(self) -> str | None:
        """The string a record keeps: bare for Claude, "<source>/<id>" otherwise."""
        if self.source is Source.CLAUDE:
            return self.model
        return f"{self.source}/{self.model}"


def source_of(text: str | None) -> Source:
    """The source a model string names, without checking the id; never raises."""
    return _split(text)[0]


def _split(text: str | None) -> tuple[Source, str]:
    """text's source and the name after its prefix (all of it when it has none).

    The one place a model string is tidied: spaces around it and around the prefix don't
    count, nor does the prefix's case, so every reader of one string names one source.
    """
    cleaned = (text or "").strip()
    prefix, slash, rest = cleaned.partition("/")
    prefix = prefix.strip().lower()
    if slash and prefix in tuple(Source):
        return Source(prefix), rest.strip()
    return Source.CLAUDE, cleaned


def _check_name(name: str) -> None:
    """Refuse a name outside NAME_CHARS or MAX_NAME. A bad character is named by its code:
    shown as it is, it may be invisible or pass for another.

    Raises:
        ModelRefused: See above.
    """
    end = NAME_CHARS.match(name).end()
    if end < len(name):
        raise ModelRefused(
            f"The model name has a character model names can't have (U+{ord(name[end]):04X})."
        )
    if not 0 < len(name) <= MAX_NAME:
        raise ModelRefused("The model name is empty or too long.")


def parse_ref(text: str | None) -> ModelRef:
    """Read a model string. None or "" is Claude's default.

    A "codex/" or "local/" prefix sets the source and "claude/" is dropped; anything else
    (other slashes included) is a Claude name. See _split for spaces and case. Use the
    result (its stored form), not text, from here on.

    Raises:
        ModelRefused: A character model names can't have, an empty or too long name, a Codex
            or local id of the wrong shape, or a Claude name that starts with a prefix itself.
            A local id may also be an absolute path (PATH_ID).
    """
    source, name = _split(text)
    if source is Source.CLAUDE and not (text or "").strip():
        return ModelRef(source, None)
    # _split has cut the spaces at both ends.
    if source is Source.LOCAL and len(name) <= MAX_PATH_ID and PATH_ID.fullmatch(name):
        return ModelRef(source, name)
    _check_name(name)
    if source is Source.CLAUDE:
        if _split(name)[1] != name:  # Stored bare, it would read as that prefix.
            raise ModelRefused(f"{text!r} isn't a usable model name.")
        return ModelRef(source, name)
    if not OTHER_ID.fullmatch(name) or ".." in name or "//" in name:
        raise ModelRefused(f"{text!r} isn't a usable model name.")
    return ModelRef(source, name)
