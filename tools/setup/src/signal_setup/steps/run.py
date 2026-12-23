"""Runs one setup step and returns its status.

The same code serves the terminal UI and the agent's non-interactive commands; the
difference is the `Asker` passed in. A step that needs an answer the asker doesn't
have returns NEEDS_INPUT instead of guessing.
"""

import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from signal_setup import detect, platforms, progress
from signal_setup.prereqs import missing
from signal_setup.registry import Step, Tool
from signal_setup.samples import collect
from signal_setup.steps.choice_step import run_choice
from signal_setup.steps.settings_step import NEEDS_INPUT
from signal_setup.steps.settings_step import run as run_settings
from signal_setup.sync import write_marker
from signal_setup.wiring import EMAIL_PATTERN, set_env_value

# The argv field the console's port fills (the logon step's -Port {port}).
PORT_FIELD = "{" + progress.PORT_ANSWER + "}"


class Asker(Protocol):
    """Where a step's answers come from: the terminal, or the agent's command-line flags."""

    interactive: bool  # True at the terminal; the agent's asker has no answers to prompt for

    def say(self, text: str) -> None:
        """Show a line to the user."""

    def confirm(self, question: str, default: bool) -> bool | None:
        """Yes/no; None when there's no answer yet."""

    def text(self, question: str) -> str | None:
        """A typed value; None when there's no answer yet."""


class LogAsker:
    """Prints what a step says, as it says it; has no answers (run and copy ask nothing).

    For steps run with nobody there: `setup auto` and `setup autostart`.
    """

    interactive = False

    def say(self, text: str) -> None:
        """Print the line now, so it shows live in the setup window's log."""
        print(text, flush=True)

    def confirm(self, question: str, default: bool) -> None:
        """No answer: a step run with nobody there never asks."""
        return None

    def text(self, question: str) -> None:
        """No answer: a step run with nobody there never asks."""
        return None


def _fill(argv: tuple[str, ...], answers: dict[str, str], say: Callable[[str], None]) -> list[str]:
    """`argv` with {email}, {port} and other answers filled in. Raises KeyError if one is missing.

    A stored answer beats its default (progress.DEFAULT_ANSWERS, and a choice step's
    default, which `answers` already holds under the stored ones). {port} is the checked
    stored port (progress.stored_port: a bad one falls back to the default, with a note
    via `say`), the same one the setup window opens on.
    """
    answers = {**progress.DEFAULT_ANSWERS, **answers}
    if any(PORT_FIELD in arg for arg in argv):
        answers[progress.PORT_ANSWER] = str(progress.stored_port(answers, say))
    return [arg.format(**answers) if "{" in arg else arg for arg in argv]


def _run(root: Path, tool: Tool, step: Step, data: dict[str, Any], asker: Asker) -> str:
    """Run the step's command in the repo root, output going straight to the terminal.

    A choice the owner never made fills in its default, so a run with nobody there works.
    """
    lacking = missing(step.prereqs)
    if lacking:
        asker.say("Missing: " + "; ".join(f"{p.shown_name()} ({p.hint})" for p in lacking))
        return progress.FAILED
    here = step.argv_for(platforms.current())
    if not here:
        asker.say(f"This step is {progress.NOT_ON_THIS_OS}.")
        return progress.FAILED
    try:
        argv = _fill(here, {**tool.choice_defaults(), **data["answers"]}, asker.say)
    except KeyError as missing_answer:
        asker.say(f"Answer the {missing_answer} step first.")
        return NEEDS_INPUT
    program = shutil.which(argv[0])
    if program is None:
        asker.say(f"{argv[0]} isn't installed or isn't on PATH.")
        return progress.FAILED
    asker.say("$ " + " ".join(argv))
    # The resolved path, not the bare name: Windows only finds .exe files on its own, so
    # npm (npm.cmd) would fail to start.
    result = subprocess.run([program, *argv[1:]], cwd=root, env=platforms.child_env())
    if result.returncode == 0:
        _record_synced(root, argv)
    return progress.DONE if result.returncode == 0 else progress.FAILED


def _record_synced(root: Path, argv: list[str]) -> None:
    """After `uv sync --project <p>` succeeds, mark <p>'s venv as matching its uv.lock."""
    if argv[:2] == ["uv", "sync"] and "--project" in argv[:-1]:
        write_marker(root / argv[argv.index("--project") + 1])


def _copy(root: Path, step: Step, asker: Asker) -> str:
    """Copy an example file, keeping any copy the user already has."""
    dst = root / step.dst
    if dst.exists():
        asker.say(f"Kept your existing {step.dst}.")
        return progress.DONE
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / step.src, dst)
    asker.say(f"Copied {step.src} to {step.dst}.")
    return progress.DONE


def _manual(step: Step, asker: Asker) -> str:
    """Show instructions; done once the user says they did them."""
    asker.say(step.text + (f"\n(Details: {step.doc})" if step.doc else ""))
    answer = asker.confirm("Done?", True)
    return NEEDS_INPUT if answer is None else (progress.DONE if answer else progress.SKIPPED)


def _email(root: Path, tool: Tool, step: Step, data: dict[str, Any], asker: Asker) -> str:
    """Ask the address once, then run the step's command, which saves it.

    The command is the mail tool's own: it writes its gitignored state file. The answer
    is kept (for the sign-in step) only if that worked.
    """
    address = (asker.text(step.title) or "").strip()
    if not address:
        return NEEDS_INPUT
    if not EMAIL_PATTERN.match(address):
        asker.say(f"{address!r} doesn't look like an email address")
        return progress.FAILED
    filled = {**data, "answers": {**data["answers"], "email": address}}
    status = _run(root, tool, step, filled, asker)
    if status == progress.DONE:
        data["answers"]["email"] = address
    return status


def _env(root: Path, step: Step, asker: Asker) -> str:
    """Ask a non-secret value and save it in .env."""
    value = asker.text(step.title)
    if not value:
        return NEEDS_INPUT
    try:
        set_env_value(root, step.key, value.strip())
    except ValueError as error:
        asker.say(str(error))
        return progress.FAILED
    return progress.DONE


def run_step(root: Path, tool: Tool, step: Step, data: dict[str, Any], asker: Asker) -> str:
    """Run `step` of `tool` and record the result in `data` (unless it still needs input).

    The samples kind is terminal-only (it prompts directly); the agent uses `setup samples`.
    A tool found already set up (detect.py) is taken on with its first result: its record
    starts as the one its detection assumed, so the tool stays done.
    Returns 'done', 'skipped', 'failed' or NEEDS_INPUT.
    """
    # Read before the step runs: an install makes the very evidence detection looks for.
    found_record = detect.record_to_adopt(root, tool, data)
    if step.kind == "confirm":
        answer = asker.confirm(step.title, step.default)
        status = NEEDS_INPUT if answer is None else (progress.DONE if answer else progress.SKIPPED)
    elif step.kind == "run":
        status = _run(root, tool, step, data, asker)
    elif step.kind == "copy":
        status = _copy(root, step, asker)
    elif step.kind == "manual":
        status = _manual(step, asker)
    elif step.kind == "choice":
        status = run_choice(step, data, asker)
    elif step.kind == "email":
        status = _email(root, tool, step, data, asker)
    elif step.kind == "settings":
        status = run_settings(
            root, tool, step, data, asker, lambda again: run_step(root, tool, again, data, asker)
        )
    elif step.kind == "samples":
        mail_ready = progress.step_status(data, "mail", "signin") == progress.DONE
        status = progress.DONE if collect(root, mail_ready) else progress.SKIPPED
    else:
        status = _env(root, step, asker)
    if status != NEEDS_INPUT:
        progress.adopt(data, tool.id, found_record)
        progress.set_step(data, tool.id, step.id, status)
    return status
