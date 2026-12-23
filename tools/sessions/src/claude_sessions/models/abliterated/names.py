"""Telling an abliterated model by its name or the owner's mark."""

from collections.abc import Collection

from claude_sessions.models.ref import ModelRef, ModelRefused, Source, parse_ref

# Words a model's id or file path carries when it is such a variant.
TELLING_WORDS = ("abliterated", "uncensored", "heretic", "jailbroke", "jail-broke")
# roles.ROOM_ROLES, roles.HELPER_ROLES and U7's helper jobs, repeated: roles imports models
# (tests compare them).
ROOM_ROLE_NAMES = ("room_agent", "room_request")
HELPER_ROLE_NAMES = ("helper", "helper_reviewer")
HELPER_JOBS = ("building", "reviewing", "planning", "design")


def has_telling_word(text: str) -> bool:
    """Whether text holds one of TELLING_WORDS, in any case."""
    lowered = text.lower()
    return any(word in lowered for word in TELLING_WORDS)


def is_abliterated(ref: ModelRef, marked: Collection[str] = ()) -> bool:
    """True for a local model whose id says so, or that `marked` ("local/<id>") names.

    A name match can't be unmarked: marks only add.
    """
    if ref.source is not Source.LOCAL or ref.model is None:
        return False
    return has_telling_word(ref.model) or ref.stored in marked


def needs_restart(current: str | None, target: ModelRef, marked: Collection[str] = ()) -> bool:
    """Whether moving a running agent from the stored model `current` to `target` must
    restart it: its tools are set at launch, and differ for an abliterated model."""
    try:
        now = parse_ref(current)
    except ModelRefused:
        return True  # What it runs on can't be told, so its tools aren't trusted.
    return is_abliterated(now, marked) or is_abliterated(target, marked)
