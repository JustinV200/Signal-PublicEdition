"""Quote a save name for the words the console shows, the same text as the page's `quoteName`
(`web/src/state/actions/actionLabels.ts`)."""

import json
import unicodedata

# Characters a save name could hide behind: controls, bidi and other invisible format
# characters, line and paragraph separators, and lone surrogates (by category), plus
# the default-ignorable letters and marks no category catches: Hangul fillers,
# variation selectors, the combining grapheme joiner and the like (an explicit list,
# the same as the page's, so a Unicode update on one side can't make them differ).
_HIDDEN_CATEGORIES = frozenset({"Cc", "Cf", "Zl", "Zp", "Cs"})
_INVISIBLE_RANGES = (
    (0x034F, 0x034F),
    (0x115F, 0x1160),
    (0x17B4, 0x17B5),
    (0x180B, 0x180F),
    (0x2065, 0x2065),
    (0x3164, 0x3164),
    (0xFE00, 0xFE0F),
    (0xFFA0, 0xFFA0),
    (0xFFF0, 0xFFF8),
    (0xE0000, 0xE0FFF),
)


def quote_name(name: str) -> str:
    """`name` quoted for the words the console shows (`"lecture"`), hidden characters escaped.

    Args:
        name: a save name, already checked against the whiteboard's saves.

    Returns:
        The quoted text; it never raises for a str.
    """
    # JSON quoting escapes quotes and newlines, and the hidden characters are escaped
    # too, so a save name can't disguise itself as part of the words around it; every
    # other letter shows as typed. The page's quoteName (web state/actions/actionLabels.ts)
    # gives the same text, so a row doesn't change as the server's echo lands.
    return "".join(_escape_hidden(char) for char in json.dumps(name, ensure_ascii=False))


def is_invisible(char: str) -> bool:
    """True for a default-ignorable character that no category catches (_INVISIBLE_RANGES).

    Args:
        char: One character.
    """
    code = ord(char)
    return any(low <= code <= high for low, high in _INVISIBLE_RANGES)


def _escape_hidden(char: str) -> str:
    """`char`, or its `\\uXXXX` escape when it is hidden (see _INVISIBLE_RANGES)."""
    if not is_invisible(char) and unicodedata.category(char) not in _HIDDEN_CATEGORIES:
        return char
    code = ord(char)
    if code > 0xFFFF:  # As a UTF-16 pair, like JSON's own escapes and the page's.
        code -= 0x10000
        return f"\\u{0xD800 + (code >> 10):04x}\\u{0xDC00 + (code & 0x3FF):04x}"
    return f"\\u{code:04x}"
