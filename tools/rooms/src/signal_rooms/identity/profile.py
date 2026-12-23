"""The install's profile: display name, machine name and an optional local avatar path.

Stored in profile.json (not secret). The fingerprint is derived from the identity key, never
stored. Names are checked here because they travel in the signed hello and show up on other
people's screens: control and format characters (newlines, bidi overrides) are refused.
"""

import json
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from signal_rooms.identity.fingerprint import fingerprint
from signal_rooms.owner_only import read_text, write_json_atomic

PROFILE_FILE = "profile.json"
PROFILE_VERSION = 1
MAX_NAME_CHARS = 64
# Cc = control (newline, NUL), Cf = format (bidi overrides, zero-width joiners).
BLOCKED_CATEGORIES = ("Cc", "Cf")


class ProfileError(ValueError):
    """A name or the avatar path is invalid, or profile.json is missing or malformed."""


@dataclass(frozen=True)
class Profile:
    """What this install shows to others. `avatar_path` stays local until M4 sends it."""

    display_name: str
    machine_name: str
    avatar_path: str | None = None
    v: int = PROFILE_VERSION


def validate_name(text: object, field: str) -> str:
    """Return `text` stripped, if it is a 1..64 character string without control characters.

    Raises:
        ProfileError: Not a string, empty, too long or holds a Cc/Cf character.
    """
    if not isinstance(text, str):
        raise ProfileError(f"{field} must be text.")
    name = text.strip()
    if not 1 <= len(name) <= MAX_NAME_CHARS:
        raise ProfileError(f"{field} must be 1 to {MAX_NAME_CHARS} characters.")
    if any(unicodedata.category(char) in BLOCKED_CATEGORIES for char in name):
        raise ProfileError(f"{field} can't hold control or invisible formatting characters.")
    return name


def check_avatar(avatar_path: str | None) -> str | None:
    """Return the avatar path if it names an existing file (or is None).

    Raises:
        ProfileError: The path isn't a string or no file is there.
    """
    if avatar_path is None:
        return None
    if not isinstance(avatar_path, str) or not Path(avatar_path).is_file():
        raise ProfileError("avatar_path must name an existing file.")
    return avatar_path


def load_profile(state_dir: Path) -> Profile:
    """Read and re-validate profile.json.

    Raises:
        ProfileError: Missing, unreadable or invalid.
    """
    path = state_dir / PROFILE_FILE
    try:
        data = json.loads(read_text(path))
    except FileNotFoundError:
        raise ProfileError(
            f"No profile yet ({path} is missing); run `rooms identity init`."
        ) from None
    except (OSError, ValueError) as error:
        raise ProfileError(f"Can't read {path}: {error}") from None
    if not isinstance(data, dict) or data.get("v") != PROFILE_VERSION:
        raise ProfileError(f"{path} isn't a version {PROFILE_VERSION} profile.")
    return Profile(
        validate_name(data.get("display_name"), "display_name"),
        validate_name(data.get("machine_name"), "machine_name"),
        check_avatar(data.get("avatar_path")),
    )


def save_profile(state_dir: Path, profile: Profile) -> None:
    """Validate and write profile.json.

    Raises:
        ProfileError: A field is invalid.
        OSError: The file couldn't be written.
    """
    data = {
        "v": PROFILE_VERSION,
        "display_name": validate_name(profile.display_name, "display_name"),
        "machine_name": validate_name(profile.machine_name, "machine_name"),
        "avatar_path": check_avatar(profile.avatar_path),
    }
    write_json_atomic(state_dir / PROFILE_FILE, data, owner_only=False)


def wire_profile(profile: Profile, identity_public_key: str) -> dict:
    """The profile as it goes in a hello: names plus the fingerprint of `identity_public_key`."""
    return {
        "v": PROFILE_VERSION,
        "display_name": profile.display_name,
        "machine_name": profile.machine_name,
        "fingerprint": fingerprint(bytes.fromhex(identity_public_key)),
    }
