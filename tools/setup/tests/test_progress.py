"""Progress: resume after a stop, optional skips, skipped tools, picks, Windows-only steps."""

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from signal_setup import progress, registry
from signal_setup.cli.agent import AgentAsker, choose
from signal_setup.steps import run


def test_tool_status_through_a_resumed_setup(tmp_path: Path) -> None:
    calendar = registry.by_id("calendar")
    data = progress.load(tmp_path)
    assert progress.tool_status(data, calendar, "windows") == ""
    progress.set_step(data, "calendar", "install", progress.DONE)
    progress.save(tmp_path, data)  # setup stopped here

    data = progress.load(tmp_path)
    assert progress.tool_status(data, calendar, "windows") == "started"
    for step in ("google-api", "signin"):
        progress.set_step(data, "calendar", step, progress.DONE)
    progress.set_step(data, "calendar", "schedule", progress.SKIPPED)  # optional
    assert progress.tool_status(data, calendar, "windows") == progress.DONE

    progress.set_skipped(data, "calendar")
    assert progress.tool_status(data, calendar, "windows") == progress.SKIPPED
    progress.set_step(data, "calendar", "install", progress.DONE)  # re-running un-skips
    assert progress.tool_status(data, calendar, "windows") == progress.DONE


def test_picking_skips_only_tools_setup_has_a_record_for(tmp_path: Path) -> None:
    # Regression: picking one tool marked every other one skipped, so a tool set up by
    # hand (no record) stopped reading as found the first time the wizard opened.
    data = progress.load(tmp_path)
    progress.set_step(data, "usage", "install", progress.DONE)
    progress.save(tmp_path, data)

    choose(tmp_path, ["brief"])

    tools = progress.load(tmp_path)["tools"]
    assert tools["usage"]["skipped"] and not tools["brief"]["skipped"]
    assert "mail" not in tools
    assert not progress.has_record({"tools": tools}, "brief")  # picked, no step run yet


@pytest.mark.parametrize("settled", [progress.DONE, progress.SKIPPED])
def test_tool_with_only_optional_steps_is_done_once_one_is_settled(tmp_path, settled) -> None:
    # Regression: picking copytone (two optional steps) read done before anything happened.
    copytone = registry.by_id("copytone")
    data = progress.load(tmp_path)
    progress.set_skipped(data, "copytone", False)  # what picking it records
    assert progress.tool_status(data, copytone, "windows") == progress.STARTED

    progress.set_step(data, "copytone", "voice-test", settled)
    assert progress.tool_status(data, copytone, "windows") == progress.DONE


def test_powershell_steps_are_reported_not_dropped_on_linux() -> None:
    # A PowerShell-only step has no command on Linux: named as "not on this OS", while a
    # step with a linux_argv (calendar's schedule) runs there. Windows loses nothing.
    # Every real schedule step has a linux_argv, so one is taken off mail-digest's.
    digest, calendar = registry.by_id("mail-digest"), registry.by_id("calendar")
    steps = tuple(replace(s, linux_argv=()) if s.id == "schedule" else s for s in digest.steps)
    digest = replace(digest, steps=steps)
    assert "schedule" in {s.id for s in progress.unavailable_steps(digest, "linux")}
    assert "schedule" not in {s.id for s in progress.applicable_steps(digest, "linux")}
    assert "schedule" in {s.id for s in progress.applicable_steps(calendar, "linux")}
    assert not progress.unavailable_steps(digest, "windows")
    assert progress.applicable_steps(digest, "windows") == digest.steps


def test_run_steps_start_the_resolved_program(tmp_path: Path, monkeypatch) -> None:
    # Regression: a bare "npm" can't start on Windows (npm.cmd isn't an .exe).
    started = []
    monkeypatch.setattr(run.shutil, "which", lambda name: rf"C:\nodejs\{name}.CMD")
    monkeypatch.setattr(
        run.subprocess,
        "run",
        lambda argv, cwd, **_: started.append(argv) or SimpleNamespace(returncode=0),
    )
    console = registry.by_id("console")

    status = run.run_step(
        tmp_path, console, console.step("web-deps"), progress.load(tmp_path), AgentAsker(None, None)
    )

    assert status == progress.DONE
    assert started[0][0] == r"C:\nodejs\npm.CMD"


def test_load_drops_a_step_the_registry_no_longer_has(tmp_path: Path) -> None:
    data = progress.load(tmp_path)
    progress.set_step(data, "console", "claim", progress.DONE)  # id no longer in the registry
    progress.set_step(data, "console", "install", progress.DONE)
    progress.save(tmp_path, data)

    steps = progress.load(tmp_path)["tools"]["console"]["steps"]

    assert steps == {"install": progress.DONE}
