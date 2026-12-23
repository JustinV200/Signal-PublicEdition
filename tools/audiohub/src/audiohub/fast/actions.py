"""FastPath: matches a spoken request to a fast command and answers it (plan D7).

`answer(command)` runs the command's CLI through the injected runner and
returns the line to speak; it never raises. A failed or timed-out CLI gives
"Couldn't do that: <fixed reason>". NEW isn't answered here: it acts on main,
which the voice loop's relay owns.
"""

import re

from audiohub.fast import commands as c
from audiohub.fast.cli_runner import CliRunner, FastCommandError, run_tool_cli, tool_argv

AUDIOHUB, SLEEPMODE, BRIEF_TOOL = "audiohub", "sleepmode", "brief"
NOW_PLAYING_PREFIX = "Now playing:"
NO_STATUS_LINE = "Couldn't tell what's playing."
NOTHING_NEW = "Nothing new in the brief."
MAX_BRIEF_TITLES = 5
# `brief show --plain` lists each entry as "- REF title"; details are indented below it.
_BRIEF_ITEM = re.compile(r"^- \S+ (?P<title>.+)$")
# Actions that run one fixed command and say a fixed line: (tool, args, reply).
_FIXED: dict[str, tuple[str, tuple[str, ...], str]] = {
    c.PAUSE: (AUDIOHUB, ("music", "pause"), "Paused."),
    c.PLAY: (AUDIOHUB, ("music", "play"), "Playing."),
    c.NEXT: (AUDIOHUB, ("music", "next"), "Skipped."),
    c.PREV: (AUDIOHUB, ("music", "prev"), "Went back."),
    c.SLEEP: (SLEEPMODE, ("sleep",), "Sleep mode on."),
    c.WAKE: (SLEEPMODE, ("wake",), "Sleep mode off."),
}
# The CLI's own one-line answer ("Playing X." / "Queued X.") is the reply.
_SEARCHES = {c.PLAY_SEARCH: "play-search", c.QUEUE: "queue"}
# The audiohub MCP tool each music action matches, so the voice loop's music
# pause treats it like main asking for it (loop/music_pause.py note_tool_call).
MUSIC_TOOLS = {
    c.PAUSE: "music_pause",
    c.PLAY: "music_play",
    c.PLAY_SEARCH: "music_search_and_play",
    c.NEXT: "music_next",
    c.PREV: "music_previous",
}


class FastPath:
    """The command table and the CLI calls behind it."""

    def __init__(self, run: CliRunner = run_tool_cli) -> None:
        """Args: run: runs one argv and returns its stdout (a fake in tests)."""
        self._run = run

    def match(self, request: str) -> c.FastCommand | None:
        """The fast command `request` is, or None when it goes to main."""
        return c.match(request)

    def answer(self, command: c.FastCommand) -> str:
        """Run `command` (blocking, up to the CLI timeout) and return what to say.

        A failed CLI becomes the reply, never an exception.

        Raises:
            ValueError: `command` is NEW, which no CLI answers (a caller bug).
        """
        try:
            return self._answer(command)
        except FastCommandError as error:
            return f"Couldn't do that: {error.reason}"

    def _answer(self, command: c.FastCommand) -> str:
        if command.action in _FIXED:
            tool, args, reply = _FIXED[command.action]
            self._call(tool, *args)
            return reply
        if command.action == c.VOLUME:
            self._call(AUDIOHUB, "music", "volume", command.argument)
            return f"Volume {command.argument}."
        if command.action in _SEARCHES:
            verb = _SEARCHES[command.action]
            return _first_line(self._call(AUDIOHUB, "music", verb, "--", command.argument))
        if command.action == c.NOW_PLAYING:
            return _now_playing(self._call(AUDIOHUB, "music", "status"))
        if command.action == c.BRIEF:
            return _brief_titles(self._call(BRIEF_TOOL, "show", "--plain"))
        raise ValueError(f"no CLI answers the fast action {command.action!r}")

    def _call(self, tool: str, *args: str) -> str:
        return self._run(tool_argv(tool, args))


def _first_line(output: str) -> str:
    """The CLI's first non-blank line ("Done." if it printed nothing)."""
    return next((line.strip() for line in output.splitlines() if line.strip()), "Done.")


def _now_playing(output: str) -> str:
    line = next((x for x in output.splitlines() if x.startswith(NOW_PLAYING_PREFIX)), None)
    return line.strip() if line else NO_STATUS_LINE


def _brief_titles(output: str) -> str:
    """The brief's entry titles as one spoken line, at most MAX_BRIEF_TITLES of them."""
    titles = [m["title"] for line in output.splitlines() if (m := _BRIEF_ITEM.match(line))]
    if not titles:
        return NOTHING_NEW
    shown = " ".join(f"{title.rstrip('.')}." for title in titles[:MAX_BRIEF_TITLES])
    more = len(titles) - MAX_BRIEF_TITLES
    tail = f" And {more} more on the brief." if more > 0 else ""
    return f"In the brief: {shown}{tail}"
