"""What a server's model turned out to be on disk, and the rules its files must pass."""

import re
from dataclasses import dataclass
from pathlib import Path

from claude_sessions.models.ref import ModelRefused

CANT_CHECK_WORDS = "Signal can't check this model's file."
PROJECTOR_PREFIX = "mmproj"
GGUF_MAGIC = b"GGUF"
PART_NAME = re.compile(r"(.*)-(\d{5})-of-(\d{5})(\.gguf)", re.IGNORECASE)


class CantCheck(ModelRefused):
    """The file can't be found or checked, or isn't what was approved; str() says which."""

    def __init__(self, words: str = CANT_CHECK_WORDS) -> None:
        super().__init__(words)


@dataclass(frozen=True)
class Found:
    """One model as its server describes it.

    Attributes:
        server: "lm_studio", "ollama" or "llama_cpp".
        uploader: Who made it, or None when the server doesn't say.
        format: "gguf" or "safetensors".
        folder: What `names` are relative to; None for Ollama, which gives a digest.
        names: The files, the main one first.
        digest: Ollama's digest, else "".
        path: The main file's path for the telling words; "" when the server gives none.
    """

    server: str
    uploader: str | None
    format: str
    folder: Path | None = None
    names: tuple[str, ...] = ()
    digest: str = ""
    path: str = ""


def parts_of(main: Path) -> list[Path]:
    """Every part of a split model, `main`'s name first; [main] when it isn't split.

    Raises:
        CantCheck: A part is missing.
    """
    match = PART_NAME.fullmatch(main.name)
    if match is None:
        return [main]
    stem, _, total, suffix = match.groups()
    parts = [
        main.with_name(f"{stem}-{number:05d}-of-{total}{suffix}")
        for number in range(1, int(total) + 1)
    ]
    if not parts or not all(part.is_file() for part in parts):
        raise CantCheck()
    return parts


def projectors_of(folder: Path) -> list[Path]:
    """The vision projector files beside a model."""
    return sorted(
        file
        for file in folder.iterdir()
        if file.is_file()
        and file.name.lower().startswith(PROJECTOR_PREFIX)
        and file.name.lower().endswith(".gguf")
    )


def require_gguf(file: Path) -> None:
    """
    Raises:
        CantCheck: It isn't a file that starts like a GGUF one.
    """
    if not file.is_file():
        raise CantCheck()
    with file.open("rb") as handle:
        if handle.read(len(GGUF_MAGIC)) != GGUF_MAGIC:
            raise CantCheck()
