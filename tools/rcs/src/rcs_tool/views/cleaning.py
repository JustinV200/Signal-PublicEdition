"""clean_line: outside text made safe for one line of a brief entry.

Line breaks and tabs become spaces, then every character signal_brief's entry
checks reject is removed (signal_brief.strip_forbidden, the same rule as
check_text), runs of spaces collapse, and the result is cut to length.
"""

import re

from signal_brief import strip_forbidden

from rcs_tool.views.caps import cap_text

_LINE_BREAKS = re.compile(r"[\r\n\t]")
_SPACE_RUNS = re.compile(r" {2,}")


def clean_line(text: str, max_chars: int) -> str:
    """`text` on one line, without forbidden characters, at most `max_chars` long.

    Args:
        text: Outside text (a message body, a contact name).
        max_chars: The cap (140 for a brief title, 600 for its detail).

    Returns:
        The cleaned text; may be "".
    """
    one_line = strip_forbidden(_LINE_BREAKS.sub(" ", text))
    return cap_text(_SPACE_RUNS.sub(" ", one_line).strip(), max_chars)
