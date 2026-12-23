"""The words a refusal uses for what it didn't write: a file's name and a disk error.

A file name can be chosen by someone else and the system's error text carries paths, so
neither goes into a refusal as it is.
"""

import errno

from signal_console.actions import is_invisible

MAX_FILE_CHARS = 80
# Prints as nothing (an empty braille cell), yet counts as printable and isn't invisible
# by the save-name rule.
_BLANK_BRAILLE = "\u2800"


def is_hidden(char: str) -> bool:
    """A character that wouldn't show: unprintable, invisible or an empty braille cell."""
    return not char.isprintable() or is_invisible(char) or char == _BLANK_BRAILLE


def file_words(path: str) -> str:
    """A file's path for a refusal: quoted, hidden characters as `<U+XXXX>`, cut at 80."""
    shown = "".join(
        f"<U+{ord(char):04X}>" if is_hidden(char) else char for char in path[:MAX_FILE_CHARS]
    )
    return f'"{shown}"' if len(path) <= MAX_FILE_CHARS else f'"{shown}\u2026" (cut short)'


def os_error_words(error: OSError) -> str:
    """Why the disk said no, in our words, with no path and none of the system's text."""
    if isinstance(error, (FileNotFoundError, NotADirectoryError)):
        return "a file or folder isn't there"
    if isinstance(error, PermissionError):
        return "a file is open in another program, or you don't have access to it"
    if error.errno == errno.ENOSPC:
        return "the disk is full"
    return "the disk reported an error"
