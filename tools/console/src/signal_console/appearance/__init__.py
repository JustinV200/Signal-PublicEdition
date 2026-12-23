"""Public API of signal_console.appearance: the saved theme and High contrast switch (plan D14)."""

from signal_console.appearance.store import (
    APPEARANCE_FILE,
    DEFAULT_THEME,
    PHONE_APPEARANCE_FILE,
    THEMES,
    AppearanceError,
    load_appearance,
    save_appearance,
    start_phone_appearance,
)

__all__ = [
    "APPEARANCE_FILE",
    "DEFAULT_THEME",
    "PHONE_APPEARANCE_FILE",
    "THEMES",
    "AppearanceError",
    "load_appearance",
    "save_appearance",
    "start_phone_appearance",
]
