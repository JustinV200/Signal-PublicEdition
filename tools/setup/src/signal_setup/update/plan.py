"""What an update needs, from the paths it changed, and the words shown before it. Pure."""

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from signal_setup.autostart.scheduler import TaskState

WEB_PREFIX = "tools/console/web/"
WEB_LOCK = WEB_PREFIX + "package-lock.json"
DEPENDENCY_FILES = ("pyproject.toml", "uv.lock")
TRADING_DESK = "signal-trading-desk.service"
JOB_HUNT = "signal-jobhunt.timer"
TIMER_SUFFIX = ".timer"
# `sessions list` prints "<id>  <state> (live)  <repo>  ..." per agent; these states are mid-turn.
_BUSY_AGENT = re.compile(r"^(\S+)  (?:working|awaiting_permission|asking)\b", re.MULTILINE)


@dataclass(frozen=True)
class Needs:
    """What has to be done after the pull.

    Attributes:
        sync: The projects (tools or packages, by folder name) whose dependencies changed.
        web_packages: The console page's own packages changed.
        web_build: The console page changed.
    """

    sync: frozenset[str]
    web_packages: bool
    web_build: bool

    def is_empty(self) -> bool:
        """Nothing to sync or build."""
        return not (self.sync or self.web_packages or self.web_build)


def needs(changed_paths: list[str]) -> Needs:
    """What an update that changed these repo-relative paths needs."""
    projects = set()
    for path in changed_paths:
        parts = path.split("/")
        if len(parts) == 3 and parts[0] in ("tools", "packages") and parts[2] in DEPENDENCY_FILES:
            projects.add(parts[1])
    return Needs(
        sync=frozenset(projects),
        web_packages=WEB_LOCK in changed_paths,
        web_build=any(path.startswith(WEB_PREFIX) for path in changed_paths),
    )


def everything(project_names: Iterable[str]) -> Needs:
    """Every project synced and the page rebuilt: what to do when it isn't known what's done."""
    return Needs(sync=frozenset(project_names), web_packages=True, web_build=True)


def _json_line(text: str) -> dict:
    """The first line of `text` that is a JSON object ({} when there is none)."""
    for line in text.splitlines():
        try:
            found = json.loads(line)
        except ValueError:
            continue
        if isinstance(found, dict):
            return found
    return {}


def open_trades(stats_json: str) -> int | None:
    """How many trades the desk has open, from `trading-desk stats --json`; None when unread."""
    rows = _json_line(stats_json).get("rows")
    if not isinstance(rows, list):
        return None
    try:
        return sum(int(row["open"]) for row in rows)
    except (KeyError, TypeError, ValueError):
        return None


def application_going(status_json: str) -> bool | None:
    """Whether a job-application run is going, from `jobhunt status`; None when unread."""
    going = _json_line(status_json).get("going")
    return going if isinstance(going, bool) else None


def busy_agents(listed: str) -> list[str]:
    """The ids of the agents in the middle of something, from what `sessions list` printed."""
    return _BUSY_AGENT.findall(listed)


def warnings(
    states: Mapping[str, TaskState],
    busy: list[str] | None,
    desk_open: int | None = None,
    job_going: bool | None = None,
) -> list[str]:
    """What the restart interrupts, a sentence each.

    Args:
        states: The units, from the scheduler.
        busy: The busy agents' ids, or None when they couldn't be read.
        desk_open: The trading desk's open trades, or None when they couldn't be read.
        job_going: Whether a job application run is going, or None when that couldn't be read.
    """
    running = [name for name, state in states.items() if state.running]
    if not running:
        return ["None of Signal's services run now, so nothing is restarted."]
    lines = ["Signal is off while this runs, usually a minute or two."]
    if busy is None:
        lines.append("WARNING: couldn't check whether agents are working. Any that are will stop.")
    elif busy:
        are = "agent is" if len(busy) == 1 else "agents are"
        lines.append(f"WARNING: {len(busy)} {are} working and will stop: {', '.join(busy)}.")
    lines.append("Main starts again by itself. Restart other agents from the console.")
    if TRADING_DESK in running:
        held = (
            "couldn't tell whether it has open trades"
            if desk_open is None
            else (f"it has {desk_open} open trade{'' if desk_open == 1 else 's'}")
        )
        lines.append(
            f"WARNING: the trading desk restarts too ({held}). It watches nothing until it's back."
        )
    if jobs := [name.removesuffix(TIMER_SUFFIX) for name in running if name.endswith(TIMER_SUFFIX)]:
        lines.append(f"WARNING: these jobs are running and will be cut off: {', '.join(jobs)}.")
    if JOB_HUNT in running and job_going is not False:
        lines.append(
            "WARNING: a job application is in progress and will be cut off."
            if job_going
            else "WARNING: couldn't tell whether a job application is in progress."
        )
    return lines
