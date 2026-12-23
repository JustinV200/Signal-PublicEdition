"""Which version a new agent gets when the owner switched a model to Abliterated."""

from claude_sessions.models.abliterated.names import ROOM_ROLE_NAMES
from claude_sessions.models.abliterated.settings import AbliteratedSettings
from claude_sessions.models.ref import ModelRef, parse_ref

SWAPPED_WORDS = "Abliterated version, as picked in Settings > Models."
UNPINNED_WORDS = "Normal version: the abliterated one's file isn't pinned."
NOT_ALLOWED_WORDS = "Normal version: {} may not use the abliterated one."
# These jobs do their work by reading, so they are swapped without an opt-in.
READING_JOBS = ("reviewing", "planning", "design")
WHO = {"main": "main", "manager": "managers", "room_agent": "rooms", "room_request": "rooms"}


def swap_variant(
    ref: ModelRef, role: str | None, job: str | None, settings: AbliteratedSettings
) -> tuple[ModelRef, str | None]:
    """The model a NEW agent launches on in place of `ref`, and the sentence why.

    Only launch_model calls this: resumes and restarts keep the model on their record.

    Args:
        ref: What was asked for.
        role: The new agent's role.
        job: A helper's job.
        settings: The owner's abliterated settings.

    Returns:
        (ref, None) when no other version is on; else the model and the sentence.
    """
    target = settings.variant.get(ref.stored or "")
    if target is None:
        return ref, None
    pin = settings.pins.get(target)
    if pin is None or pin.normal != ref.stored:
        return ref, UNPINNED_WORDS
    if not _is_swapped(role, job, settings):
        who = WHO.get(role or "", "builders" if job == "building" else "this job")
        return ref, NOT_ALLOWED_WORDS.format(who)
    return parse_ref(target), SWAPPED_WORDS


def _is_swapped(role: str | None, job: str | None, settings: AbliteratedSettings) -> bool:
    if role in ROOM_ROLE_NAMES:
        return settings.rooms
    if role in ("main", "manager"):
        return role in settings.write_roles
    if role == "helper":
        return job in READING_JOBS or (job == "building" and job in settings.write_roles)
    return False
