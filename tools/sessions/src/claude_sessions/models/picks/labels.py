"""A model's name in words, as the agent tree and the model menu show it."""

import re
from collections.abc import Collection

from claude_sessions.models.abliterated import is_abliterated
from claude_sessions.models.ranking import SAME_MODEL_SUFFIX
from claude_sessions.models.ref import ModelRef, Source

DEFAULT_LABEL = "Claude's default"
# Claude's names for more than one model, in words.
ALIAS_LABELS = {
    "default": DEFAULT_LABEL,
    "best": "Best available",
    "opusplan": "Opus to plan, Sonnet to work",
}
LONG_CONTEXT = "[1m]"
LONG_CONTEXT_WORDS = ", 1M context"
# A llama.cpp id that is a file's path, on either system; "org/name" is not one.
FILE_PATH = re.compile(r"(?:[/~\\]|[A-Za-z]:)")
# "opus", or an id that gives a version: "claude-sonnet-5-6".
CLAUDE_NAME = re.compile(r"(?:claude-)?(fable|mythos|opus|sonnet|haiku)(?:-(\d+)(?:-(\d+))?)?")


def label(ref: ModelRef, marked: Collection[str] = ()) -> str:
    """ "Opus, 1M context", "qwen3:0.6b, local", "gpt-6.2-sol, Codex" or "Claude's default".

    A local model named by its file's path shows the file name only: no screen shows a path.
    An abliterated one (by name, or in `marked`) always says so.
    """
    if ref.source is Source.LOCAL:
        word = ", Abliterated" if is_abliterated(ref, marked) else ""
        return f"{_local_name(ref.model or '')}, local{word}"
    if ref.source is Source.CODEX:
        return f"{ref.model}, Codex"
    if ref.model is None:
        return DEFAULT_LABEL
    if ref.model in ALIAS_LABELS:
        return ALIAS_LABELS[ref.model]
    match = CLAUDE_NAME.fullmatch(SAME_MODEL_SUFFIX.sub("", ref.model))
    if match is None:
        return ref.model
    family, major, minor = match.groups()
    version = ".".join(part for part in (major, minor) if part)
    name = f"{family.capitalize()} {version}".rstrip()
    return name + LONG_CONTEXT_WORDS if ref.model.lower().endswith(LONG_CONTEXT) else name


def _local_name(model: str) -> str:
    return re.split(r"[\\/]", model)[-1] if FILE_PATH.match(model) else model
