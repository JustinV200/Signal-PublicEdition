"""Whether a daemon's text shows something about a file on this PC, so the page mustn't get it.

Part of signal_console.rooms: the error table and the shapes both use it.
"""

import re

_PATH = re.compile(
    r"(?i:\bfile:/)"
    r"|(?<![A-Za-z])[A-Za-z]:[\\/]"  # a drive letter; "https://" has a letter before its "s:"
    r"|\\\\[^\\\s]+\\"  # \\server\
    r"|(?<![:\w/])//[^\s/]+/"  # //server/, but not a URL's
    r"|(?<![\w./])/(?!/)[^\s/'\"]+/[^\s/'\"]"  # two or more POSIX parts; not "/clear"
)
_OS_ERROR_MARKS = ("[Errno ", "[WinError ")


def holds_local_path(text: object) -> bool:
    """True for text with an absolute path or an OS error's mark in it; False for non-text."""
    if not isinstance(text, str):
        return False
    return bool(_PATH.search(text)) or any(mark in text for mark in _OS_ERROR_MARKS)
