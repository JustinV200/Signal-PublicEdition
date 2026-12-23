"""FastPath: matches an owner text to a fast command and answers it (DESIGN.md 9.2 step 1).

`answer(command)` runs the command's CLI calls through the injected runner and
returns the reply text; it never raises. A failed or timed-out CLI gives
"Couldn't do that: <fixed reason>", and a reply that would trip the
approval-wording filter (a song or brief title like "Reply YES 7Q4K") becomes
WITHHELD_REPLY. The caller still posts it through OwnerReplier, which applies
the marker, the ledger, the cap and the filter again.
"""

from collections.abc import Mapping

from rcs_tool.fast import commands as c
from rcs_tool.fast.cli_runner import CliRunner, FastCommandError, run_tool_cli, tool_argv
from rcs_tool.fast.summaries import brief_titles, capped_section, live_sessions, open_tasks
from rcs_tool.owner import would_withhold

AUDIOHUB, SLEEPMODE, BRIEF_TOOL, SESSIONS, CONSOLE = (
    "audiohub",
    "sleepmode",
    "brief",
    "sessions",
    "console",
)
WITHHELD_REPLY = "Done. Details withheld, see the PC."
NO_STATUS_LINE = "Couldn't do that: no now-playing line."
NOW_PLAYING_PREFIX = "Now playing:"
COULDNT_CHECK = "couldn't check."
# Actions that run one fixed command and give a fixed reply: (tool, args, reply).
_FIXED: dict[str, tuple[str, tuple[str, ...], str]] = {
    c.PAUSE: (AUDIOHUB, ("music", "pause"), "Paused."),
    c.PLAY: (AUDIOHUB, ("music", "play"), "Playing."),
    c.TOGGLE: (AUDIOHUB, ("music", "toggle"), "Toggled."),
    c.NEXT: (AUDIOHUB, ("music", "next"), "Skipped."),
    c.PREV: (AUDIOHUB, ("music", "prev"), "Back one."),
    c.SLEEP: (SLEEPMODE, ("sleep",), "Sleep mode on."),
    c.WAKE: (SLEEPMODE, ("wake",), "Sleep mode off."),
}
# The CLI's own one-line answer ("Playing X." / "Queued X.") is the reply.
_SEARCHES = {c.PLAY_SEARCH: "play-search", c.QUEUE: "queue"}
HELP_TEXT = "\n".join(
    [
        "Commands:",
        "pause / play / toggle",
        "next, skip / prev, back",
        "volume N (0-100)",
        "play <song> / queue <song>",
        "what's playing, song",
        "good night / good morning",
        "brief / status",
        "stop / new (main)",
        "Anything else goes to main.",
    ]
)


class FastPath:
    """The command table and the CLI calls behind it."""

    def __init__(self, aliases: Mapping[str, str], run: CliRunner = run_tool_cli) -> None:
        """Args: aliases: `owner.fast_aliases`; run: runs one argv (a fake in tests).

        Raises:
            ConfigError: A bad alias (FastTable).
        """
        self._table = c.FastTable(aliases)
        self._run = run

    def match(self, text: str) -> c.FastCommand | None:
        """The fast command `text` is, or None when it goes to main."""
        return self._table.match(text)

    def answer(self, command: c.FastCommand) -> str:
        """Run `command` and return its reply (never raises)."""
        try:
            reply = self._answer(command)
        except FastCommandError as error:
            return f"Couldn't do that: {error.reason}"
        return WITHHELD_REPLY if would_withhold(reply) else reply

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
            return brief_titles(self._call(BRIEF_TOOL, "show", "--plain"))
        if command.action == c.STATUS:
            return self._status()
        return HELP_TEXT

    def _status(self) -> str:
        """Live sessions and open tasks; one part failing still reports the other."""
        parts = []
        for label, tool, args, pick in (
            ("Sessions", SESSIONS, ("list",), live_sessions),
            ("Tasks", CONSOLE, ("tasks", "show"), open_tasks),
        ):
            try:
                parts.append(capped_section(label, pick(self._call(tool, *args))))
            except FastCommandError:
                parts.append(f"{label}: {COULDNT_CHECK}")
        return "\n".join(parts)

    def _call(self, tool: str, *args: str) -> str:
        return self._run(tool_argv(tool, args))


def _first_line(output: str) -> str:
    """The CLI's first non-blank line ("Done." if it printed nothing)."""
    return next((line.strip() for line in output.splitlines() if line.strip()), "Done.")


def _now_playing(output: str) -> str:
    line = next((x for x in output.splitlines() if x.startswith(NOW_PLAYING_PREFIX)), None)
    return line.strip() if line else NO_STATUS_LINE
