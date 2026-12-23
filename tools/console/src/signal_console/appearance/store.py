"""The console's look: its theme and the High contrast switch, in .state/appearance.json (plan D14).

The front end finds its theme files by itself later (c03a's glob), so the
server holds the theme slugs here to check a saved choice against.
"""

from pathlib import Path
from typing import Any

from signal_console.state_files import read_json, write_json

THEMES = (
    "quiet-desk",
    "flight-deck",
    "signal-box",
    "paper",
    "night-glass",
    "sticker-sheet",
    "nord",
    "tokyo-night",
    "midnight",
)
DEFAULT_THEME = "quiet-desk"
APPEARANCE_FILE = "appearance.json"
# The phone page's own look, beside the PC's.
PHONE_APPEARANCE_FILE = "appearance-phone.json"


class AppearanceError(ValueError):
    """The look asked for isn't valid (an unknown theme, or highContrast not a boolean)."""


def load_appearance(path: Path) -> dict[str, Any]:
    """The saved `{theme, highContrast}`, or the defaults.

    A missing, unreadable or invalid file reads as the defaults (Quiet Desk,
    High contrast off), so a bad file never breaks the page.

    Args:
        path: The appearance file.
    """
    saved = read_json(path) or {}
    try:
        return _check_appearance(saved)
    except AppearanceError:
        return {"theme": DEFAULT_THEME, "highContrast": False}


def save_appearance(path: Path, body: dict[str, Any]) -> dict[str, Any]:
    """Check and save a look; a key the body leaves out keeps its saved value.

    Args:
        path: The appearance file.
        body: `{theme?, highContrast?}` from the request.

    Returns:
        What was saved.

    Raises:
        AppearanceError: An unknown theme or a non-boolean highContrast.
        OSError: The file couldn't be written.
    """
    changes = {key: body[key] for key in ("theme", "highContrast") if key in body}
    appearance = _check_appearance(load_appearance(path) | changes)
    write_json(path, appearance)
    return appearance


def start_phone_appearance(path: Path) -> None:
    """Give the phone its own look the first time, starting from the PC's; later calls do nothing.

    Args:
        path: The PC's appearance file; the phone's is PHONE_APPEARANCE_FILE beside it.

    Raises:
        OSError: The file couldn't be written.
    """
    phone_path = path.with_name(PHONE_APPEARANCE_FILE)
    if not phone_path.exists():
        write_json(phone_path, load_appearance(path))


def _check_appearance(body: dict[str, Any]) -> dict[str, Any]:
    """`{theme, highContrast}` with only those keys; a missing key takes its default.

    Raises:
        AppearanceError: An unknown theme or a non-boolean highContrast.
    """
    theme = body.get("theme", DEFAULT_THEME)
    is_high_contrast = body.get("highContrast", False)
    if not isinstance(theme, str) or theme not in THEMES:
        raise AppearanceError(f"theme must be one of {', '.join(THEMES)}")
    if not isinstance(is_high_contrast, bool):
        raise AppearanceError("highContrast must be true or false")
    return {"theme": theme, "highContrast": is_high_contrast}
