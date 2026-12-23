"""Makes every character of a value show, so a dialog can't be told one thing and do another."""

from signal_console.actions import is_invisible

BRAILLE_BLANK = "\u2800"  # prints as nothing, yet counts as printable


def _is_hidden(char: str) -> bool:
    """Whether `char` draws nothing, or something other than itself.

    `isprintable` is false for controls, format, private, unassigned and separator
    characters, the plain space apart.
    """
    return not char.isprintable() or is_invisible(char) or char == BRAILLE_BLANK


def visible(text: str) -> str:
    """`text` with each hidden character written as `<U+00A0>`; nothing dropped or joined.

    So are a space that starts or ends the text or follows a space, and `"`, which would
    close a quoted value.
    """
    last = len(text) - 1
    shown = []
    for index, char in enumerate(text):
        is_odd_space = char == " " and (index in (0, last) or text[index - 1] == " ")
        is_written = is_odd_space or char == '"' or _is_hidden(char)
        shown.append(f"<U+{ord(char):04X}>" if is_written else char)
    return "".join(shown)


def is_plain(text: str) -> bool:
    """Whether `text` holds only tabs, line breaks and characters that show."""
    return all(char in "\t\n\r" or not _is_hidden(char) for char in text)
