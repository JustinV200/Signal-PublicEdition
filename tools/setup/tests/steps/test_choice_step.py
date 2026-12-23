"""The choice step kind: a pick stored as an answer, and that answer in a run step's argv.

Uses the console's real theme steps (tools.json): `theme`, `high-contrast`, then the
`appearance` run step that passes both to `console appearance set`.
"""

from pathlib import Path
from types import SimpleNamespace

import pytest

from signal_setup import platforms, progress, registry
from signal_setup.cli import main
from signal_setup.steps import run, run_step


class _Typed:
    """A terminal asker that types `answers` in turn (None is a bare Enter)."""

    interactive = True

    def __init__(self, answers: list[str | None]) -> None:
        self.answers = answers

    def say(self, text: str) -> None:
        """Ignore what the step shows."""

    def text(self, question: str) -> str | None:
        """The next typed answer."""
        return self.answers.pop(0)


@pytest.mark.parametrize(
    ("args", "exit_code", "stored"),
    [
        (["--value=flight-deck"], 0, "flight-deck"),
        (["--value=Night Glass"], 0, "night-glass"),  # a label works too
        ([], 0, "quiet-desk"),  # nobody answered: the default
        (["--value=neon"], 3, None),  # not an option: nothing stored, still needs you
    ],
)
def test_apply_choice_stores_the_pick(tmp_path: Path, monkeypatch, args, exit_code, stored):
    monkeypatch.setattr(main, "REPO_ROOT", tmp_path)

    assert main.main(["apply", "console", "theme", *args]) == exit_code

    assert progress.load(tmp_path)["answers"].get("theme") == stored


@pytest.mark.parametrize(
    ("typed", "stored"),
    [(["2"], "flight-deck"), (["neon", None], "quiet-desk")],  # a bad answer asks again
)
def test_terminal_choice_takes_a_number_or_enter(tmp_path: Path, typed, stored) -> None:
    tool = registry.by_id("console")
    data = progress.load(tmp_path)

    status = run_step(tmp_path, tool, tool.step("theme"), data, _Typed(typed))

    assert status == progress.DONE
    assert data["answers"]["theme"] == stored


@pytest.mark.parametrize(
    ("answers", "expected"),
    [
        ({"theme": "paper", "high_contrast": "on"}, ["paper", "--high-contrast", "on"]),
        ({}, ["quiet-desk", "--high-contrast", "off"]),  # never picked: the defaults
    ],
)
def test_run_step_gets_the_picks_in_its_argv(tmp_path: Path, monkeypatch, answers, expected):
    started = []
    monkeypatch.setattr(main, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(platforms, "current", lambda: platforms.WINDOWS)
    monkeypatch.setattr(run, "missing", lambda names: [])
    monkeypatch.setattr(run.shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(
        run.subprocess,
        "run",
        lambda argv, cwd, **_: started.append(argv) or SimpleNamespace(returncode=0),
    )
    data = progress.load(tmp_path)
    data["answers"].update(answers)
    progress.save(tmp_path, data)

    assert main.main(["apply", "console", "appearance"]) == 0

    assert started[0][-3:] == expected
