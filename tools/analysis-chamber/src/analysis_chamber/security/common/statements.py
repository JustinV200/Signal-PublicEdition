"""Split shell commands and script text into statements, and find where one starts.

personal_write_hook and raw_read_hook judge one statement at a time, so a read in one
command and a write in the next aren't mistaken for one command doing both.
"""

import re

# Statement breaks: lines, `;`, pipes and `&&` / `||`; `\r\n` is one break, like `\n`.
# A lone `\r` is not: bash reads it as part of a word, so splitting there would hide the
# rest of the command (`cat y<CR> data/raw/signal/x.txt` still reads the folder).
_STATEMENT_BREAK = re.compile(r"\r?\n|;|&&|\|\|?")


# Where a Python statement starts in a shell command or script: a line start, `;`, or
# the opening quote of `python -c "..."`. Import rules use it so the English word
# "from" in a comment or string isn't read as an import. Compile with re.MULTILINE.
# Its spaces are any whitespace but newlines (form feed and NBSP too): each line is a
# start of its own (`^`), and a run of newlines would otherwise backtrack quadratically.
STATEMENT_START = r"(?:^|[;\"'])[^\S\n]*"


def split_statements(text: str) -> list[str]:
    """The statements of a command or script: split on lines, `;`, `|`, `&&` and `||`.

    Args:
        text: A shell command or script text.

    Returns:
        The statements in order, untrimmed; empty ones stay in.
    """
    return _STATEMENT_BREAK.split(text)


def split_with_breaks(text: str) -> list[tuple[str, str]]:
    """Like split_statements, each paired with the break before it ("" for the first).

    raw_read_hook uses the break to tell a piped command (`| grep x`, reading stdin)
    from one that reads files.

    Args:
        text: A shell command or script text.

    Returns:
        (break, statement) pairs in order; break is "" for the first,
        then a line break ("\\n" or "\\r\\n"), ";", "|", "||" or "&&".
    """
    parts = re.split(f"({_STATEMENT_BREAK.pattern})", text)
    return list(zip(["", *parts[1::2]], parts[::2], strict=True))
