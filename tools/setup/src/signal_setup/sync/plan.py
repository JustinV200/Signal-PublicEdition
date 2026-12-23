"""The words for a held sync: who holds the venv and the steps that free it.

`setup sync` never stops or starts anything. When files are held it prints this instead:
each holder, the steps to run before (in order), a re-run of `setup sync`, and the steps to
put things back after. Pure text from the holders, so it is easy to test.
"""

from signal_setup.sync.holders import CONSOLE, DAEMON, EDITOR, SESSIONS, Holder

CONSOLE_TOOL = "console"
KIND_WORDS = {
    DAEMON: "the tool's own daemon (Signal's)",
    CONSOLE: "the console (Signal's)",
    SESSIONS: "the sessions daemon or one of its agents' MCP servers (Signal's)",
    EDITOR: "a VS Code or terminal Claude session (not Signal's)",
}
OTHER_WORDS = "another program (not Signal's)"


def describe(holders: list[Holder]) -> list[str]:
    """One line per holder: pid, program, and whose it is."""
    return [
        f"  pid {h.pid} {h.name}: {KIND_WORDS.get(h.kind, OTHER_WORDS)}"
        for h in sorted(holders, key=lambda h: h.pid)
    ]


def _console_steps(console_pids: list[int], enabled_tasks: frozenset[str]) -> tuple[str, str]:
    """(before, after) for a running console: its enabled autostart task, else its pids.

    An enabled task is what `on --start` puts back; a console someone started by hand
    comes back with `console open`, and a disabled task must not be turned on.
    """
    if CONSOLE_TOOL in enabled_tasks:
        return (
            f"`setup autostart {CONSOLE_TOOL} off --stop`",
            f"`setup autostart {CONSOLE_TOOL} on --start`",
        )
    pids = ", ".join(map(str, console_pids))
    return f"end the console (pid {pids})", "`console open`"


def free_steps(
    name: str,
    holders: list[Holder],
    console_pids: list[int],
    enabled_tasks: frozenset[str],
) -> tuple[list[str], list[str]]:
    """The steps to free the venv (before, ending with the re-run) and to put things back (after).

    Args:
        name: the sync target.
        holders: its holders.
        console_pids: pids of every running console process. The console step is only for a
            running console that holds the venv itself or must stop before `sessions
            shutdown` (else it would restart the daemon); an editor holder needs neither.
        enabled_tasks: tools whose setup autostart task is enabled now.

    Order: the tool's own daemon, then the console (with it up the sessions daemon would
    restart within a second), then the sessions daemon, then anything not Signal's.
    """
    kinds = {h.kind for h in holders}
    before: list[str] = []
    after: list[str] = []
    if DAEMON in kinds:
        before.append(f"`setup autostart {name} off --stop`")
        after.append(f"`setup autostart {name} on --start`")
    if console_pids and kinds & {CONSOLE, SESSIONS}:
        down, up = _console_steps(console_pids, enabled_tasks)
        before.append(down)
        after.append(up)
    if SESSIONS in kinds:
        before.append("`sessions shutdown`")
        after.append("restart each manager (they come back stopped)")
    for holder in holders:
        if holder.kind == EDITOR:
            before.append(f"close the session that runs pid {holder.pid} ({holder.name})")
        elif not holder.is_signal:
            before.append(f"end pid {holder.pid} ({holder.name}), or close what runs it")
    before.append(f"run `setup sync {name}` again")
    return before, after
