"""An in-memory owner of every schedule time, standing in for setup and the tools' own CLIs.

Setup tools (mail-digest, whiteboard, calendar) keep their time in a settings value: `setup config`
reads and writes it, `setup autostart` shows it as the task's `when`, and `autostart <tool> set`
writes it too (as the real setup does since sched-groups S1a). Contract tools (sleepmode,
trading-desk, jobhunt) keep `{schedule id: HH:MM}`: `<tool> schedules --json` lists it and
`schedules set <id> --when=` changes it. Jobhunt also answers `show --json` and `config set`.
Nothing runs a process; `ScheduleOwner.install` patches the console's runners to these.
"""

import json
from pathlib import Path
from types import SimpleNamespace

from signal_console.server.tool_pages.desk.jobhunt import settings_cli
from signal_console.server.tool_pages.frame import CliResult
from signal_console.server.tool_pages.schedule import _sources, _writes

# tool -> (setting id, "daily" or "interval")
SETUP_SETTINGS = {
    "mail-digest": ("RunTimes", "daily"),
    "whiteboard": ("RunTimes", "daily"),
    "calendar": ("IntervalMinutes", "interval"),
}
NEXT_RUN = "2026-12-21T07:00:00+00:00"


class ScheduleOwner:
    """The times every owner holds, and the fake runners that read and write them."""

    def __init__(self) -> None:
        self.settings = {"mail-digest": "07:00", "whiteboard": "09:00", "calendar": "30"}
        self.contract = {
            "sleepmode": {"wake": "07:00"},
            "trading-desk": {"market": "09:30"},
            "jobhunt": {"at-0900": "09:00"},
        }

    def install(self, monkeypatch, console) -> None:
        """Aim the console's setup runner and every tool CLI call at this owner."""
        monkeypatch.setattr(console.services.setup, "run", self.run_setup)
        for module in (_sources, _writes, settings_cli):
            monkeypatch.setattr(module, "run_tool_cli", self.run_tool_cli)

    # --- setup ---------------------------------------------------------------------------

    def _task_row(self, tool: str) -> dict:
        _, kind = SETUP_SETTINGS[tool]
        text = self.settings[tool]
        when = (
            {"kind": "daily", "times": sorted(text.split(","))}
            if kind == "daily"
            else {"kind": "interval", "minutes": int(text)}
        )
        return {
            "tool": tool,
            "task": f"Signal {tool}",
            "trigger": kind,
            "state": "on",
            "when": when,
            "next_run": NEXT_RUN,
        }

    def _setup_answer(self, args: list[str]):
        """What `setup <args>` prints (JSON), by its first words."""
        if args[0] == "status":
            return [{"id": t, "state": "active", "active": True} for t in self._every_tool()]
        if args == ["autostart"]:
            return [self._task_row(tool) for tool in SETUP_SETTINGS]
        if args[0] == "autostart" and args[2] == "set":
            tool, when = args[1], args[3].removeprefix("--when=")
            self.settings[tool] = when.removesuffix("min")
            return {"tool": tool, "task": f"Signal {tool}", "messages": ["time changed"]}
        tool = args[1]
        if args[-1] == "--list":
            return [{"id": SETUP_SETTINGS[tool][0], "value": self.settings[tool]}]
        setting_id, _, value = args[2].removeprefix("--set=").partition("=")
        self.settings[tool] = value
        return {"set": [setting_id], "errors": {}, "reruns": {}, "placeholders_left": []}

    def _every_tool(self) -> list[str]:
        return [*SETUP_SETTINGS, *self.contract]

    async def run_setup(self, call, on_line) -> int:
        """Stands in for `SetupRunner.run`: prints the owner's JSON a line at a time."""
        for line in json.dumps(self._setup_answer(call.args), indent=2).splitlines():
            await on_line(line)
        return 0

    # --- the tools' own CLIs ---------------------------------------------------------------

    def schedule_times(self, tool: str) -> list[str]:
        """The tool's HH:MM times, sorted (what `schedules --json` lists)."""
        return sorted(self.contract[tool].values())

    def _contract_rows(self, tool: str) -> dict:
        rows = [
            {
                "id": schedule_id,
                "name": schedule_id,
                "words": f"daily at {time}",
                "next_run": NEXT_RUN,
                "paused": False,
                "can_pause": True,
                "can_edit": True,
                "when": {"kind": "time_of_day", "value": time},
            }
            for schedule_id, time in self.contract[tool].items()
        ]
        return {"version": 2, "schedules": rows}

    def _set_time(self, tool: str, schedule_id: str, time: str) -> None:
        times = self.contract[tool]
        del times[schedule_id]
        # Jobhunt's ids are its times (`at-0900`), so a new time is a new id.
        new_id = f"at-{time.replace(':', '')}" if tool == "jobhunt" else schedule_id
        times[new_id] = time

    def _jobhunt(self, args: list[str]) -> dict:
        if args[:2] == ["config", "set"]:
            times = [a.removeprefix("--time=") for a in args if a.startswith("--time=")]
            self.contract["jobhunt"] = {f"at-{t.replace(':', '')}": t for t in times}
        return {"schedule": {"times": self.schedule_times("jobhunt")}}

    def _tool_answer(self, argv: list[str]) -> dict:
        if "schedules" in argv:
            at = argv.index("schedules")
            tool, args = argv[at - 1], argv[at + 1 :]
            if args[0] == "set":
                self._set_time(tool, args[1], args[2].removeprefix("--when="))
                return {}
            return self._contract_rows(tool)
        return self._jobhunt(argv[argv.index("jobhunt") + 1 :])

    async def run_tool_cli(self, argv: list[str], cwd: Path | None = None, **_: object):
        """Stands in for `run_tool_cli`: answers `<tool> schedules ...` and jobhunt's own."""
        return CliResult(0, json.dumps(self._tool_answer(argv)), "")


def fake_clock(start: float = 1000.0) -> SimpleNamespace:
    """A stand-in for the `time` module with a `monotonic` a test can advance (`.now += s`)."""
    clock = SimpleNamespace(now=start)
    clock.monotonic = lambda: clock.now
    return clock
