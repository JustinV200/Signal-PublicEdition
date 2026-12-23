"""Short text replies cut from other tools' CLI output, for the `brief` and `status` commands.

- brief_titles: entry titles only from `brief show --plain` (render_text's
  "- REF title" lines), at most MAX_BRIEF_TITLES, never details (their lines are
  indented) and never refs.
- live_sessions / open_tasks: `sessions list` lines for live sessions, and
  `console tasks show` lines for tasks not done, at most MAX_STATUS_LINES each.
"""

import re

MAX_BRIEF_TITLES = 5
MAX_STATUS_LINES = 5
MAX_LINE_CHARS = 120
BRIEF_FOOTER = "See the brief for details."
NOTHING_NEW = "Nothing new in the brief."
# render_text marks entries logged from outside; the title list keeps a short marker.
_UNTRUSTED_SUFFIX = " (from outside, untrusted)"
OUTSIDE_MARK = " (outside)"
_BRIEF_ITEM = re.compile(r"^- \S+ (?P<title>.+)$")
_LIVE_MARK = "(live)"
# console's task lines start "[5 done]" for finished tasks.
_DONE_TASK = re.compile(r"^\[\d+ done\]")


def brief_titles(output: str) -> str:
    """The reply for `brief`: a title per line, then BRIEF_FOOTER (or NOTHING_NEW)."""
    titles = []
    for line in output.splitlines():
        found = _BRIEF_ITEM.match(line)
        if found:
            title, marker = found["title"], ""
            if title.endswith(_UNTRUSTED_SUFFIX):
                title, marker = title.removesuffix(_UNTRUSTED_SUFFIX), OUTSIDE_MARK
            titles.append(_cap(title) + marker)
    if not titles:
        return NOTHING_NEW
    shown = [f"- {title}" for title in titles[:MAX_BRIEF_TITLES]]
    return "\n".join(["Brief:", *shown, BRIEF_FOOTER])


def live_sessions(output: str) -> list[str]:
    """`sessions list` lines for sessions with a live CLI."""
    return [_cap(line.strip()) for line in output.splitlines() if _LIVE_MARK in line]


def open_tasks(output: str) -> list[str]:
    """`console tasks show` task lines (not their indented notes) for tasks not done."""
    return [
        _cap(line.strip())
        for line in output.splitlines()
        if line.startswith("[") and not _DONE_TASK.match(line)
    ]


def capped_section(label: str, lines: list[str]) -> str:
    """'Label:' and at most MAX_STATUS_LINES lines plus '+N more', or 'Label: none.'."""
    if not lines:
        return f"{label}: none."
    shown = lines[:MAX_STATUS_LINES]
    more = len(lines) - len(shown)
    return "\n".join([f"{label}:", *shown, *([f"+{more} more"] if more else [])])


def _cap(line: str) -> str:
    return line if len(line) <= MAX_LINE_CHARS else line[: MAX_LINE_CHARS - 3] + "..."
