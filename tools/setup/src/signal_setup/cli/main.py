"""`setup`: the entry point. With no command it opens the setup window.

  setup [--port N]          the setup wizard in the console window (see cli/ui_launch.py);
                            N is the console's port, stored for its logon step (without
                            --port, the stored one, else 8790)
  setup ui [tool] [--port N]  the same, opened at one tool's steps
  setup --no-ui [tool]      the interactive terminal setup (resumes where it stopped)
  setup <tool>              set up (or redo) one tool in the terminal
  setup step <tool> <step>  run one step in the terminal, nothing else (no wiring);
                            the setup window's "Open a terminal" runs this
  setup auto [tools]        run the picks' automatic steps (required run and copy steps
                            that need nobody), asking nothing; see cli/auto.py
  setup tour [topic]        the guided tour of GUIDE.md (--json: its sections, for the wizard)
  setup status              each tool's platform, status and placeholders left; a tool
                            found already set up by hand reads done, and says so
                            (--json: each tool's health for the console's System tab;
                            --only a,b limits the tools, --jobs N the checks at once)
  setup test-all [--scratch DIR]
                            run every set-up tool's and package's tests; see cli/test_all.py
  setup config [tool]       change a tool's settings (--list, --set id=value for the agent)
  setup intro               the intro paragraph (the wizard's first screen)
  setup doc <tool> <step>   print the guide the registry names for a step (read-only;
                            the wizard shows it inline); see cli/doc.py
  setup autostart [tool on|off] [--start|--stop]
                            list the tools' scheduled tasks as JSON, or turn one on or
                            off (Windows); see autostart/command.py
  setup autostart <tool> check   read only: is its task registered (a verify check)
  setup autostart <tool> remove
                            delete the tool's task (not console, sessions or scheduler)
  setup autostart <tool> set --when 07:00,19:00|15min
                            change when the task runs; see autostart/edit.py
  setup active <tool> on|off [--with-needs] [--with-dependents] [--json]
                            switch a tool's Active on or off; see active/README.md
  setup sync <name>|--all   bring a venv up to date with its uv.lock; never stops anything,
                            and lists what holds it when files are held; see sync/command.py
  setup update [--check] [--yes]
                            pull, sync, build and restart Signal, after saying which agents
                            and services that interrupts (Linux); see update/README.md
The rest (list, prereqs, choose, apply, mark, plan, wire, verify, samples) are the
non-interactive commands the setup skill and the wizard call; see cli/agent.py.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from signal_setup import active, autostart, detect, health, platforms, progress, registry, settings
from signal_setup.cli import agent, config, doc, ui_launch
from signal_setup.cli.auto import run_automatic
from signal_setup.cli.parser import PORT_FLAG, build_parser, window_parser
from signal_setup.cli.test_all import run_all
from signal_setup.intro import intro_text
from signal_setup.moved_away import MovedAwayError, refuse_if_away, turns_something_on
from signal_setup.sync import behind_hint
from signal_setup.sync.command import run_sync
from signal_setup.ui import run_one_step, run_setup
from signal_setup.update import run_update
from signal_setup.wiring import WiringError, skill_hint
from signal_setup.wiring import skills as tool_skills

NO_UI_FLAG = "--no-ui"

# tools/setup/src/signal_setup/cli/main.py -> the repo root is five folders up.
REPO_ROOT = Path(__file__).resolve().parents[5]


def _address_note(root: Path, tool: registry.Tool, status: str) -> str:
    """Words for a tool in use whose email step's file (`dst`) isn't there, else ""."""
    if status not in (progress.DONE, progress.STARTED, progress.FAILED):
        return ""
    for step in tool.steps:
        if step.kind == "email" and not (root / step.dst).is_file():
            return f"  your email address is missing: run setup step {tool.id} {step.id}"
    return ""


def _status(root: Path, args: argparse.Namespace) -> int:
    """Print one line per tool: status, platform label, and any placeholders left.

    A tool setup has no record of that was found already set up (detect.py) reads `done`,
    and its line says how setup knows. With `--json`, each tool's health (active, down,
    not set up) as JSON instead; `--only` and `--jobs` (JSON only) limit which tools are
    checked and how many checks run at once. Raises KeyError (exit 2) for them without
    --json, or for an unknown tool id.
    """
    if (args.only or args.jobs) and not args.json:
        raise KeyError("--only and --jobs go with --json")
    if args.json:
        rows = health.health_rows(root, only=frozenset(args.only) or None, jobs=args.jobs)
        print(json.dumps(rows, indent=2))
        return 0
    platform = platforms.current()
    data, found, _ = detect.find(root, progress.load(root), include_skipped=True)
    inactive = active.inactive_tools(root)
    for tool in registry.load():
        status = progress.tool_status(data, tool, platform) or "not set up"
        left = settings.tool_leftovers(root, tool, data)
        note = f"  placeholders left: {', '.join(left)}" if left else ""
        note += _address_note(root, tool, status)
        if tool.id in found:
            note += f"  {detect.FOUND_WORDS}"
        if hint := behind_hint(root, tool.id):
            note += f"  {hint}"
        is_wired_tool = status == progress.DONE and tool.id not in found and tool.id not in inactive
        if is_wired_tool and (hint := skill_hint(root, tool, tool_skills.USER_SKILLS)):
            note += f"  {hint}"
        print(f"{tool.id:12} {status:10} {platforms.label(tool)}{note}")
    return 0


def _autostart(root: Path, args: argparse.Namespace) -> int:
    """`setup autostart`: the task list, or one tool's task on or off
    (Task Scheduler on Windows, systemd user units on Linux).

    Exit 1 when Task Scheduler refused a change. Raises KeyError for a tool without its
    state, or on an OS with neither (exit 2).
    """
    if args.tool is not None and args.state is None:
        raise KeyError("say on, off, remove, set or check after the tool id")
    if (args.state == "set") != (args.when is not None):
        raise KeyError("set needs --when, and --when goes only with set")
    if (args.stop and args.state != "off") or (args.start and args.state != "on"):
        raise KeyError("--start goes with on, and --stop with off")
    scheduler = autostart.default_scheduler()
    try:
        if args.tool is None:
            return autostart.list_autostart(root, scheduler)
        if args.state == "check":
            return autostart.check_autostart(root, args.tool, scheduler)
        if args.state == "remove":
            return autostart.remove_autostart(root, args.tool, scheduler)
        if args.state == "set":
            return autostart.set_when(root, args.tool, args.when, scheduler)
        if args.state == "on" and args.tool in active.state.inactive_tools(root):
            raise autostart.AutostartRefused(
                f"{args.tool} is switched off (Active): switch it on in Settings > Tools first"
            )
        change = autostart.Change(args.tool, args.state == "on", args.start, args.stop)
        return autostart.set_autostart(root, change, autostart.Deps(scheduler))
    except RuntimeError as error:  # Task Scheduler refused: its own words, no trace
        print(f"setup autostart: {error}", file=sys.stderr)
        return 1


def _dispatch(root: Path, args: argparse.Namespace) -> int:
    """Run the parsed command."""
    commands = {
        "status": lambda: _status(root, args),
        "ui": lambda: ui_launch.launch(root, args.tool, args.port),
        "intro": lambda: print(intro_text()) or 0,
        "doc": lambda: doc.show_guide(root, args.tool, args.step),
        "step": lambda: run_one_step(root, args.tool, args.step),
        "auto": lambda: run_automatic(root, args.tools),
        "test-all": lambda: run_all(root, scratch=args.scratch),
        "config": lambda: config.run_command(root, args),
        "tour": lambda: doc.show_tour(root, args.topic, args.json),
        "list": lambda: agent.list_tools(root),
        "prereqs": lambda: agent.check_prereqs(args.tools),
        "choose": lambda: agent.choose(root, args.tools),
        "apply": lambda: agent.apply(root, args.tool, args.step, args.answer, args.value),
        "mark": lambda: agent.mark(root, args.tool, args.step, args.status),
        "plan": lambda: agent.plan(root),
        "wire": lambda: agent.wire(root, args.yes),
        "verify": lambda: agent.verify_tools(root, args.tools),
        "autostart": lambda: _autostart(root, args),
        "active": lambda: active.run_active(
            root,
            active.Request(args.tool, args.state == "on", args.with_needs, args.with_dependents),
            args.json,
        ),
        "sync": lambda: run_sync(root, args.name, args.all),
        "update": lambda: run_update(root, args.check, args.yes),
        "samples": lambda: agent.samples_command(root, args.action, args.args, args.kind),
    }
    return commands[args.command]()


def main(argv: Sequence[str] | None = None) -> int:
    """Run `setup`. Returns the exit code.

    2 for a bad command or unknown tool/step, 1 when wiring left a config file alone
    (or `setup doc` found no guide).
    """
    argv = list(sys.argv[1:] if argv is None else argv)
    tool_ids = {t.id for t in registry.load()}
    try:
        if not argv or argv[0].startswith(PORT_FLAG):
            args = window_parser().parse_args(argv)
            refuse_if_away(REPO_ROOT)
            return ui_launch.launch(REPO_ROOT, port=args.port)
        if argv[0] == NO_UI_FLAG or argv[0] in tool_ids:
            rest = argv[1:] if argv[0] == NO_UI_FLAG else argv
            refuse_if_away(REPO_ROOT)
            run_setup(REPO_ROOT, rest[0] if rest else None)
            return 0
        args = build_parser().parse_args(argv)
        if turns_something_on(args):
            refuse_if_away(REPO_ROOT)
        return _dispatch(REPO_ROOT, args)
    except MovedAwayError as error:
        print(f"setup: {error}", file=sys.stderr)
        return 1
    except KeyError as error:
        print(f"setup: error: {error.args[0]}", file=sys.stderr)
        return 2
    except WiringError as error:  # a config file setup won't overwrite: one sentence, no trace
        print(error, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped. Progress is saved; run setup again to carry on.")
        return 130
