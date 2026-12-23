"""The shape rules for a room's tool picks and approved skills.

Part of store/: `room_settings` validates every settings file and submission with these.
"""

import re
from collections.abc import Mapping

from signal_rooms.store.errors import StoreError

MAX_TOOL_PICKS = 256
MAX_APPROVED_SKILLS = 256
TOOL_PICK_PATTERN = re.compile(r"^[A-Za-z0-9_.:*-]{1,128}$")
SKILL_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


def check_picks(picks: tuple[str, ...]) -> None:
    """Raise StoreError unless `picks` are at most 256 well-formed, unique tool names."""
    if len(picks) > MAX_TOOL_PICKS:
        raise StoreError(f"at most {MAX_TOOL_PICKS} tool picks")
    # Type-check each item before set(): an unhashable item would raise TypeError.
    for pick in picks:
        if not isinstance(pick, str) or not TOOL_PICK_PATTERN.fullmatch(pick):
            raise StoreError(f"bad tool pick {pick!r}")
    if len(set(picks)) != len(picks):
        raise StoreError("tool picks must be unique")


def check_skills(skills: Mapping[str, str]) -> None:
    """Raise StoreError unless `skills` maps at most 256 skill names to sha256 hex hashes."""
    if not isinstance(skills, Mapping) or len(skills) > MAX_APPROVED_SKILLS:
        raise StoreError(f"approved_skills must be a map of at most {MAX_APPROVED_SKILLS}")
    for name, digest in skills.items():
        if not isinstance(name, str) or not SKILL_NAME_PATTERN.fullmatch(name):
            raise StoreError(f"bad skill name {name!r}")
        if not isinstance(digest, str) or not SHA256_PATTERN.fullmatch(digest):
            raise StoreError(f"skill {name} needs a sha256 hex hash")
