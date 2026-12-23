"""A fake PC for machine/: the programs it runs (PowerShell, systemctl, setup, sessions,
jobhunt) answered from in-memory tasks, units and processes. Nothing real is touched.

Each switch of a task or unit is one "change"; `crash_after` raises before the next one.
"""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from signal_fleet.errors import FleetError
from signal_fleet.paths import FleetPaths
from signal_fleet.proc import Done

BIN = "C:\\bin"


class Crash(Exception):
    """The fake PC lost power."""


@dataclass
class Task:
    """A task or unit. `tool` None: setup doesn't know it."""

    tool: str | None
    enabled: bool = True
    running: bool = False
    trigger: str = "logon"
    program: str = f"{BIN}\\uvw.exe"
    arguments: str = ""


@dataclass
class FakePc:
    paths: FleetPaths
    tasks: dict[str, Task] = field(default_factory=dict)
    processes: list[dict] = field(default_factory=list)
    inactive: set[str] = field(default_factory=set)
    going: list = field(default_factory=list)  # `jobhunt status` answers, the last one repeats
    calls: list[str] = field(default_factory=list)  # what was changed, in order
    crash_after: int | None = None
    sessions_listed: int = 0

    def change(self, what: str) -> None:
        if self.crash_after is not None:
            if not self.crash_after:
                self.crash_after = None
                raise Crash(what)
            self.crash_after -= 1
        self.calls.append(what)

    def on(self) -> set[str]:
        return {name for name, task in self.tasks.items() if task.enabled}

    def running(self) -> set[str]:
        return {name for name, task in self.tasks.items() if task.running}

    def add_process(self, pid: int, parent: int, exe: str, command: str) -> None:
        self.processes.append(
            {"pid": pid, "parent": parent, "exe": exe, "command": command, "created": pid}
        )

    def add_chain(self, tool: str, first_pid: int, launcher_parent: int = 4) -> None:
        """A daemon as Windows shows it: uvw, uv, the venv's pythonw, the base pythonw."""
        repo = str(self.paths.repo_root)
        venv = f"{repo}\\tools\\{tool}\\.venv\\Scripts\\pythonw.exe"
        base = "C:\\Python312\\pythonw.exe"
        tail = f"-m signal_{tool} daemon"
        arguments = f'run --project "{repo}\\tools\\{tool}" --frozen pythonw {tail}'
        plain = arguments.replace('"', "")
        chain = [
            (f"{BIN}\\uvw.exe", f'"{BIN}\\uvw.exe" {arguments}'),
            (f"{BIN}\\uv.exe", f'"{BIN}\\uv.exe" {plain}'),
            (venv, f'"{venv}" {tail}'),
            (base, f'"{base}" {tail}'),
        ]
        parent = launcher_parent
        for pid, (exe, command) in enumerate(chain, first_pid):
            self.add_process(pid, parent, exe, command)
            parent = pid
        self.tasks[f"Signal {tool} daemon"].arguments = arguments

    def pids(self) -> set[int]:
        return {p["pid"] for p in self.processes}

    # The programs.

    def run(self, argv, *, stdin=None, cwd=None, timeout_s=0) -> Done:
        if argv[0] == "powershell":
            return _done(self._powershell(argv[-1]))
        if argv[0] == "systemctl":
            return _done(self._systemctl(list(argv[2:])))
        assert argv[0] == "uv", argv
        return self._tool(list(argv[argv.index("--frozen") + 1 :]))

    def _tool(self, args: list[str]) -> Done:
        args = [a for a in args if a != "--no-sync"]
        if args[:2] == ["setup", "autostart"]:
            rows = [
                {
                    "tool": task.tool,
                    "task": name,
                    "trigger": task.trigger,
                    "state": "on" if task.enabled else "off",
                }
                for name, task in self.tasks.items()
                if task.tool
            ]
            return _done(json.dumps(rows))
        if args[:2] == ["setup", "status"]:
            ids = args[args.index("--only") + 1].split(",")
            return _done(json.dumps([{"id": i, "active": i not in self.inactive} for i in ids]))
        if args[:2] == ["sessions", "shutdown"]:
            self.calls.append("sessions shutdown")
            return _done("")
        if args[:2] == ["sessions", "list"]:
            self.sessions_listed += 1
            return _done("[]")
        assert args[:2] == ["jobhunt", "status"], args
        answer = self.going.pop(0) if len(self.going) > 1 else self.going[0]
        out = answer if isinstance(answer, str) else json.dumps({"going": answer})
        # A failed last run exits 1; `going` still counts.
        return Done(1, out.encode(), "status said")

    def _powershell(self, script: str) -> str:
        if "GetTasks" in script:
            return json.dumps(
                [
                    {
                        "name": name,
                        "enabled": task.enabled,
                        "running": task.running,
                        "actions": {"program": task.program, "arguments": task.arguments},
                    }
                    for name, task in self.tasks.items()
                ]
            )
        if "Stop-Process" in script:
            for pid, created in re.findall(r"ProcessId=(\d+)'\n.*?-eq (\d+)", script):
                self.change(f"end {pid}")
                self.processes = [
                    p
                    for p in self.processes
                    if (p["pid"], p["created"]) != (int(pid), int(created))
                ]
            return ""
        if "Win32_Process" in script:
            return json.dumps(self.processes)
        name, what = re.search(
            r"GetTask\('((?:[^']|'')*)'\)(\.[^)]*(?:\(\$null\))?)", script
        ).groups()
        task = self.tasks[name.replace("''", "'")]
        self.change(f"{name} {what}")
        if what == ".Enabled = $true":
            task.enabled = True
        elif what == ".Enabled = $false":
            task.enabled = False
        elif what.startswith(".Run"):
            if not task.enabled:
                raise FleetError("Task Scheduler won't run a disabled task")
            task.running = True
        else:
            assert what.startswith(".Stop"), what
            task.running = False
        return ""

    def _systemctl(self, args: list[str]) -> str:
        verb, names = args[0], [a for a in args[1:] if not a.startswith("-")]
        if verb in ("list-unit-files", "list-units"):
            return "".join(f"{name} x\n" for name in self.tasks)
        if verb == "show":
            blocks = [self._show(name, args[1]) for name in names]
            return "\n\n".join(blocks)
        for name in names:
            self.change(f"{verb} {name}")
            task = self.tasks[name]
            if verb == "enable":
                task.enabled = True
            elif verb == "disable":
                task.enabled, task.running = False, task.running and "--now" not in args
            else:
                assert verb in ("start", "stop"), verb
                task.running = verb == "start"
        return ""

    def _show(self, name: str, asked: str) -> str:
        task = self.tasks.get(name)
        values = {
            "LoadState": "loaded" if task else "not-found",
            "UnitFileState": "enabled" if task and task.enabled else "disabled",
            "ActiveState": "active" if task and task.running else "inactive",
            "ExecStart": "{ path=/usr/bin/x ; argv[]=/usr/bin/x /opt/other.sh --key k ; }",
        }
        wanted = asked.removeprefix("--property=").split(",")
        if "--value" in asked or len(wanted) == 1:
            return values[wanted[0]]
        return "\n".join(f"{key}={values[key]}" for key in wanted)


def _done(out: str) -> Done:
    return Done(0, out.encode(), "")


def make_paths(tmp_path: Path, *tools: str) -> FleetPaths:
    """A checkout under tmp_path with a .venv for each tool."""
    paths = FleetPaths(repo_root=tmp_path / "Signal", home=tmp_path / "home")
    for tool in ("setup", *tools):
        (paths.repo_root / "tools" / tool / ".venv").mkdir(parents=True)
    paths.repo_root.mkdir(exist_ok=True)
    return paths
