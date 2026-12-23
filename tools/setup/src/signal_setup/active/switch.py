"""Turning one tool's Active switch on or off: what `setup active` does (M2 plan, D4).

Off: the tool's scheduled tasks or units are disabled and stopped, its MCP servers leave
`enabledMcpjsonServers` and join `disabledMcpjsonServers`, and the hooks setup added for
it come out through the wiring ledger. Its settings, data and setup record stay, so on
needs no new setup. On reverses it: the tool is wired back in, its servers come off the
disabled list, and the tasks that were enabled at off are enabled again (a logon daemon
is started too).

Off for a tool other Active tools need, and on for a tool whose needs are off, change
nothing unless the caller says to take those along (with_dependents, with_needs): the
outcome lists them in `blocked_by` instead. The state is saved before anything is
touched, so a `setup wire` running meanwhile already honours it.
"""

from dataclasses import dataclass, field
from pathlib import Path

from signal_setup import autostart, detect, platforms, progress, registry, wiring
from signal_setup.active import needs, state

# No switch at all (spec 7.5): the console is the app, setup is the Set up buttons, publish
# never runs as a tool, and phone-app is the phone app.
UNSWITCHABLE = {
    "console": "the console is the app itself",
    "setup": "setup is what the Set up buttons run",
    "publish": "publish is a private-only command that never runs as a tool",
    "phone-app": "phone-app is the phone app",
}
# Only Show tab, never Active off (D4): its daemon runs main and every manager, and the
# reload that follows each switch goes through it.
ALWAYS_ON = {
    "sessions": "its daemon runs main and every manager, and every switch reloads them through it",
}
LOGON_TRIGGER = "logon"  # a daemon's task: on means it runs again now, not at next logon


@dataclass(frozen=True)
class Request:
    """One `setup active <tool> on|off` and its flags."""

    tool: str
    turn_on: bool
    with_needs: bool = False
    with_dependents: bool = False


@dataclass(frozen=True)
class Outcome:
    """What a switch did: the tools it switched, or the ones that blocked it."""

    tool: str
    active: bool  # the tool's Active state now
    switched: list[str] = field(default_factory=list)
    blocked_by: list[str] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)


def refusal(request: Request) -> str | None:
    """Why this tool can't be switched this way, in words, or None when it can."""
    if request.tool in UNSWITCHABLE:
        return f"{request.tool} has no Active switch: {UNSWITCHABLE[request.tool]}."
    if request.tool in ALWAYS_ON and not request.turn_on:
        return f"{request.tool} can't be switched off: {ALWAYS_ON[request.tool]}."
    return None


def _set_tasks(
    root: Path, tool_id: str, restore: list[str] | None, scheduler: autostart.Scheduler
) -> list[str]:
    """Disable and stop the tool's tasks (restore None), or re-enable those in `restore`.

    Off records which tasks were enabled (state.remember_tasks); on gets that list, so a
    task the owner had turned off stays off, and a logon daemon among them starts again.
    A task that was never registered is left alone. Returns what happened, in words.
    """
    rows = [
        row
        for row in autostart.rows(root, scheduler)
        if row["tool"] == tool_id and row["state"] != autostart.MISSING
    ]
    if restore is None:
        state.remember_tasks(root, tool_id, [r["task"] for r in rows if r["state"] == autostart.ON])
        for row in rows:
            scheduler.disable(row["task"])
            scheduler.stop(row["task"])  # as `setup autostart <tool> off --stop`
        return [f"Turned '{row['task']}' off and stopped it." for row in rows]
    words = []
    for row in (r for r in rows if r["task"] in restore):
        scheduler.enable(row["task"])
        if row["trigger"] == LOGON_TRIGGER and not row["running"]:
            scheduler.start(row["task"])
        words.append(f"Turned '{row['task']}' on.")
    return words


def _record_found(root: Path, tool_ids: list[str], found: detect.Found) -> None:
    """Save the assumed record of each tool here that was found set up by hand.

    So it stays set up while it's off (its check may fail with it stopped), and a later
    `setup wire`, which reads only the saved record, keeps what on wires back in.
    """
    saved = progress.load(root)
    for tool_id in tool_ids:
        if tool_id in found.ids:
            # Switching is deliberate: a found tool's record replaces a skipped one (adopt
            # alone would leave it, as it keeps any existing record).
            if saved["tools"].get(tool_id, {}).get("skipped"):
                saved["tools"].pop(tool_id)
            progress.adopt(saved, tool_id, found.progress["tools"][tool_id])
    progress.save(root, saved)


def _blockers(request: Request, set_up: frozenset[str], inactive: frozenset[str]) -> list[str]:
    """The tools that must switch along with this one: off needs, or on dependents."""
    if request.turn_on:
        return needs.inactive_needs(request.tool, inactive)
    return needs.active_dependents(request.tool, inactive, set_up)


def switch(root: Path, request: Request, scheduler: autostart.Scheduler) -> Outcome:
    """Switch `request.tool` (and, when allowed, what it drags along) on or off.

    Args:
        root: The repo root.
        request: The tool, on or off, and the two flags.
        scheduler: The autostart backend (autostart.default_scheduler(), a fake in tests).

    Returns:
        The outcome. With `blocked_by` set nothing was changed.

    Raises:
        KeyError: The tool is unknown, has no such switch (the reason, in words), or isn't
            set up.
        WiringError: A config file couldn't be safely rewritten.
        RuntimeError: Task Scheduler refused a change.
    """
    reason = refusal(request)
    if reason:
        raise KeyError(reason)
    registry.by_id(request.tool)  # an unknown id: KeyError listing the valid ones
    platform = platforms.current()
    found = detect.find(root, progress.load(root), include_skipped=True)
    data = found.progress
    set_up = frozenset(
        t.id for t in registry.load() if progress.tool_status(data, t, platform) == progress.DONE
    )
    if request.tool not in set_up:
        raise KeyError(f"{request.tool} isn't set up, so it has no switch yet; set it up first")
    inactive = state.inactive_tools(root)
    along = _blockers(request, set_up, inactive)
    is_allowed = request.with_needs if request.turn_on else request.with_dependents
    if along and not is_allowed:
        return Outcome(request.tool, request.tool not in inactive, blocked_by=along)
    targets = [request.tool, *along]
    _record_found(root, targets, found)
    # Read before set_active, which drops these records when turning on.
    restores = {t: state.enabled_tasks(root, t) if request.turn_on else None for t in targets}
    state.set_active(root, targets, request.turn_on)
    messages = []
    for tool_id in targets:
        tool = registry.by_id(tool_id)
        messages += wiring.set_tool_wiring(root, tool, data, platform, is_active=request.turn_on)
        messages += _set_tasks(root, tool_id, restores[tool_id], scheduler)
    return Outcome(request.tool, request.turn_on, switched=targets, messages=messages)
