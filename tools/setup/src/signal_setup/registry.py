"""The tool registry: what each Signal tool needs, its setup steps, and how it's wired.

Loads data/tools.json (shared with the setup skill) into frozen dataclasses. The JSON
is the single source of truth; nothing here hard-codes a tool.
"""

import json
import re
from dataclasses import dataclass, field, fields
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Any

# A tool skill's name: also its folder under tools/<id>/skills/ and ~/.claude/skills/, which
# setup writes and deletes, so nothing else may get through.
SKILL_NAME = re.compile(r"[a-z0-9-]{1,64}")

# Step kinds the runner knows (see data/tools.json's _comment for what each does).
STEP_KINDS = frozenset(
    {"run", "copy", "manual", "confirm", "choice", "email", "env", "samples", "settings"}
)
# The kinds that can run with nobody there: a command, or copying an example file.
UNATTENDED_KINDS = frozenset({"run", "copy"})


@dataclass(frozen=True)
class Step:
    """One setup step of a tool. Optional steps can be skipped without skipping the tool."""

    id: str
    title: str
    kind: str
    optional: bool = False
    default: bool = True
    terminal: bool = False
    # Opens the owner's browser to sign in (mail and calendar `signin`): someone must be there.
    opens_browser: bool = False
    argv: tuple[str, ...] = ()
    # The command on Linux, where `argv` (a PowerShell script) can't run. A step with
    # neither a usable `argv` nor this has no command on that OS (argv_for gives ()).
    linux_argv: tuple[str, ...] = ()
    src: str = ""
    dst: str = ""
    text: str = ""
    doc: str = ""
    key: str = ""
    group: str = ""
    edits: tuple[dict[str, str], ...] = ()
    # A choice step's options ({value, label}) and the value preselected; the pick is
    # stored as the answer `key`, which a later run step's argv names as {key}.
    options: tuple[dict[str, str], ...] = ()
    default_option: str = ""
    prereqs: tuple[str, ...] = ()
    mcp: tuple[str, ...] = ()
    permissions: tuple[str, ...] = ()
    statusline: bool = False
    # Registers a scheduled Claude run with tools (jobhunt's and mail-digest's `schedule`):
    # it acts with nobody asked, so once done the consent page shows the tool's `consent`.
    unattended_claude: bool = False

    def argv_for(self, platform: str) -> tuple[str, ...]:
        """The command to run on `platform`; () when the step has none there ("not on this OS").

        PowerShell commands are Windows-only, and `linux_argv` is for Linux only.
        """
        if platform == "linux" and self.linux_argv:
            return self.linux_argv
        if platform != "windows" and self.argv[:1] == ("powershell",):
            return ()
        return self.argv

    def is_automatic(self) -> bool:
        """True when `setup auto` runs it unasked: a required run or copy step that needs nobody.

        Optional run steps register scheduled tasks or build Docker images, so each waits
        for its own click; terminal steps take a secret, and browser sign-ins need the owner.
        """
        return self.kind in UNATTENDED_KINDS and not (
            self.optional or self.terminal or self.opens_browser
        )


@dataclass(frozen=True)
class Hook:
    """A Claude Code hook a tool adds: run `module` with the tool's venv Python on `event`."""

    event: str
    module: str
    matcher: str = ""
    timeout: int = 0
    isolated: bool = False
    is_async: bool = False


@dataclass(frozen=True)
class Tool:
    """One Signal tool and everything setup does for it."""

    id: str
    name: str
    description: str
    platforms: tuple[str, ...]
    steps: tuple[Step, ...]
    # Where the setup window's Pick page lists it (Core, Everyday, Hardware, Extras), and
    # what it costs to set up, in a few words ("15 min, Google account").
    group: str = ""
    cost: str = ""
    # One plain line for the consent page: what Claude may do without asking once the
    # tool's rules and hooks are added ("Claude can search, read and draft mail ...").
    consent: str = ""
    verify: tuple[str, ...] = ()
    # The check on Linux, where `verify` (a PowerShell script) can't run.
    linux_verify: tuple[str, ...] = ()
    # The sentence a failed verify shows when the check doesn't give its own fix.
    fix: str | None = None
    # Local, gitignored paths only a machine where the tool was set up has (its venv, a
    # run-log folder). A tool setup has no record of counts as set up only when they all
    # exist and its check passes (detect.py); with none it is never found that way.
    evidence: tuple[str, ...] = ()
    prereqs: tuple[str, ...] = ()
    needs: tuple[str, ...] = ()
    mcp: tuple[str, ...] = ()
    permissions: tuple[str, ...] = ()
    hooks: tuple[Hook, ...] = field(default=())
    # True when the tool offers `<tool> schedules --json` (the tool schedules contract,
    # spec 7.18), so the console's Scheduler page asks it for its schedules.
    schedules: bool = False
    # Skills the tool ships in tools/<id>/skills/<name>/, installed into ~/.claude/skills/
    # while it's wired (wiring/skills).
    skills: tuple[str, ...] = ()

    def verify_for(self, platform: str) -> tuple[str, ...]:
        """The check command on `platform`."""
        if platform == "linux" and self.linux_verify:
            return self.linux_verify
        return self.verify

    def step(self, step_id: str) -> Step:
        """The step called `step_id`. Raises KeyError if the tool has no such step."""
        for step in self.steps:
            if step.id == step_id:
                return step
        raise KeyError(f"{self.id} has no step {step_id!r}")

    def choice_defaults(self) -> dict[str, str]:
        """Each choice step's answer key and default value: what {key} is until one is picked."""
        return {s.key: s.default_option for s in self.steps if s.kind == "choice"}

    def all_prereqs(self) -> tuple[str, ...]:
        """The programs the tool and any of its steps need, by prereq name (may repeat)."""
        return (*self.prereqs, *(name for step in self.steps for name in step.prereqs))


@dataclass(frozen=True)
class Autostart:
    """A scheduled task `setup autostart` turns on or off (data/tools.json's `autostart`).

    `task` may hold {checkout} and {port} (the console's name). A missing task registers
    through the tool's `step`, or, for a tool setup doesn't list yet (rcs), its own `argv`.
    `protected` (words, or empty) marks a task that can't be removed here and says why (the
    console reads it to disable its Edit, Pause and Remove); `impact` is what removing the
    task costs, in words.
    """

    tool: str
    task: str
    trigger: str
    step: str = ""
    name: str = ""
    argv: tuple[str, ...] = ()
    # The Linux unit (data/tools.json's `units` id) this task is, where Task Scheduler
    # has no task: autostart names the task by its unit file there.
    unit: str = ""
    protected: str = ""
    impact: str = ""
    # The settings id (data/settings/<tool>.json) that holds this task's times or interval;
    # `set --when` writes it there and re-registers through `step`.
    when_setting: str = ""
    # Command-line token runs that mark this daemon's process when it was started outside
    # its task, {port} filled in (autostart/processes.py matches them).
    process: tuple[str, ...] = ()


@dataclass(frozen=True)
class Unit:
    """A systemd user unit or .desktop launcher setup installs on Linux (data/tools.json's
    `units` and `launchers`).

    `argv` may hold {port}; argv[0] is a program found on PATH, made absolute at install.
    A launcher's `name` is its menu title. A unit `name` ending in "@" is a template:
    `instance` ({port}) names the instance enabled, and `%i` in `argv` is systemd's
    instance name.
    """

    id: str
    name: str
    description: str
    argv: tuple[str, ...]
    interval: str = ""
    calendar: str = ""
    instance: str = ""

    def enabled_name(self, port: str) -> str:
        """The unit file `systemctl enable` takes: the timer if it has one, else the service
        (a template's instance, e.g. signal-console@8790.service)."""
        if self.interval or self.calendar:
            return f"{self.name}.timer"
        return f"{self.name}{self.instance.replace('{port}', port)}.service"


def _tuples(raw: dict[str, Any], cls: type) -> dict[str, Any]:
    """Keep only `cls`'s fields from `raw`, turning lists into tuples (frozen dataclasses)."""
    names = {f.name for f in fields(cls)}
    return {k: tuple(v) if isinstance(v, list) else v for k, v in raw.items() if k in names}


def _hook(raw: dict[str, Any]) -> Hook:
    """A Hook from its JSON form ("async" is a Python keyword, so it maps to is_async)."""
    raw = dict(raw)
    raw["is_async"] = raw.pop("async", False)
    return Hook(**_tuples(raw, Hook))


def _check_step(tool_id: str, step: Step) -> None:
    """Raise ValueError on an unknown kind, or a choice step without a key, options or a
    default among its option values."""
    where = f"{tool_id}.{step.id}"
    if step.kind not in STEP_KINDS:
        raise ValueError(f"{where}: unknown step kind {step.kind!r}")
    if step.kind != "choice":
        return
    values = [option.get("value") for option in step.options]
    if not step.key or not values or step.default_option not in values:
        raise ValueError(f"{where}: a choice needs a key, options and a default among them")


def check_skill_name(tool_id: str, name: Any) -> None:
    """Raise ValueError unless `name` is a safe skill folder name (SKILL_NAME)."""
    if not (isinstance(name, str) and SKILL_NAME.fullmatch(name)):
        raise ValueError(f"{tool_id}: bad skill name {name!r}")


def skill_source(tool_id: str, name: str) -> Path:
    """Where a tool's skill ships, relative to the repo root."""
    return Path("tools") / tool_id / "skills" / name


def _tool(raw: dict[str, Any]) -> Tool:
    """A Tool from its JSON form. Raises ValueError on a bad step or skill name."""
    steps = tuple(Step(**_tuples(s, Step)) for s in raw["steps"])
    for step in steps:
        _check_step(raw["id"], step)
    hooks = tuple(_hook(h) for h in raw.get("hooks", ()))
    rest = _tuples({k: v for k, v in raw.items() if k not in ("steps", "hooks")}, Tool)
    tool = Tool(steps=steps, hooks=hooks, **rest)
    for name in tool.skills:
        check_skill_name(tool.id, name)
    return tool


@cache
def _data() -> dict[str, Any]:
    """data/tools.json, parsed once."""
    text = resources.files("signal_setup").joinpath("data/tools.json").read_text("utf-8")
    return json.loads(text)


@cache
def load() -> tuple[Tool, ...]:
    """Every tool in data/tools.json, in setup order."""
    return tuple(_tool(raw) for raw in _data()["tools"])


@cache
def autostarts() -> tuple[Autostart, ...]:
    """Every scheduled task `setup autostart` manages, in data/tools.json's order."""
    return tuple(Autostart(**_tuples(raw, Autostart)) for raw in _data().get("autostart", ()))


def units(key: str = "units") -> tuple[Unit, ...]:
    """Every systemd unit (`units`) or .desktop launcher (`launchers`) setup installs on
    Linux, in data/tools.json's order."""
    return tuple(Unit(**_tuples(raw, Unit)) for raw in _data().get(key, ()))


def by_id(tool_id: str) -> Tool:
    """The tool called `tool_id`. Raises KeyError listing the valid ids."""
    for tool in load():
        if tool.id == tool_id:
            return tool
    raise KeyError(f"unknown tool {tool_id!r}; choose from: {', '.join(t.id for t in load())}")
