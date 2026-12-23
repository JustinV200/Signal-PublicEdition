"""Maps a keystroke table's characters to what pynput's Controller.press takes."""

from pynput.keyboard import Key

# Characters that need a pynput Key enum instead of a raw string.
SPECIAL_KEYS = {
    " ": Key.space,
    "\n": Key.enter,
    "\t": Key.tab,
}


def key_for(char: str) -> Key | str:
    """The pynput key for char: a Key enum for space, newline and tab, else char itself."""
    return SPECIAL_KEYS.get(char, char)
