"""Tests for settings loading, validation and saving."""

import json

import pytest

from jobhunt_tool.cli.main import main
from jobhunt_tool.paths import EXAMPLE_PATH
from jobhunt_tool.settings import (
    DEFAULTS,
    ConfigError,
    apply_changes,
    load_repaired,
    load_settings,
    save_settings,
)

GOOD = [
    (None, DEFAULTS),
    ("[run]\nper_run = 7\n", None),
    (EXAMPLE_PATH.read_text(encoding="utf-8"), DEFAULTS),  # drift guard
]
BAD = [
    ("[run]\nper_run = 0\n", "per_run"),
    ('[schedule]\ntimes = ["25:00"]\n', "times"),
    ('[schedule]\ntimes = ["09:00", "09:00"]\n', "times"),
    ("[schedule]\ndays = []\n", "days"),
    ("[schedule]\nevery_hours = 5\n", "every_hours"),
    ('[schedule]\nmode = "every"\nstart = "21:00"\nend = "09:00"\n', "start"),
    ('[run]\nmodel = "gpt"\n', "model"),
    ("[schedule\n", "can't be read"),
    (f'[run]\nfield = "{"x" * 61}"\n', "field"),
    ('[run]\nlevel = "junior"\n', "level"),
    ('[run]\nsources = ["a;b"]\n', "sources"),
    (f'[run]\nsources = ["{"x" * 201}"]\n', "sources"),
    ('[run]\nsources = ["web-search", "web-search"]\n', "sources"),
    ('[scan]\ntitle_words = ["a;b"]\n', "title_words"),
    (f"[scan]\nsearches = {[str(i) for i in range(11)]}\n", "searches"),
]


@pytest.mark.parametrize(("text", "expected"), GOOD)
def test_load_settings_good(tmp_path, text, expected):
    path = tmp_path / "config.toml"
    if text is not None:
        path.write_text(text, encoding="utf-8")
    loaded = load_settings(path)
    if expected is None:  # partial file: the rest comes from the defaults
        assert loaded.run.per_run == 7
        assert loaded.schedule == DEFAULTS.schedule
    else:
        assert loaded == expected


@pytest.mark.parametrize(("text", "words"), BAD)
def test_load_settings_bad(tmp_path, text, words):
    path = tmp_path / "config.toml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError, match=words):
        load_settings(path)


def test_save_round_trip(tmp_path):
    path = tmp_path / "config.toml"
    changed = apply_changes(
        DEFAULTS,
        {
            "mode": "every",
            "times": ["14:00", "08:30"],
            "days": ["fri", "mon"],
            "paused": True,
            "until": "2030-01-02",
            "model": "sonnet",
            "locations": ['say "hi" \\ there', "Zürich", "rocket 🚀"],
            "field": "nursing",
            "level": "senior",
            "sources": [
                "web-search",
                "NHS Jobs",
                "http://jobs.nhs.uk",
                "www.nhs.uk/a",
                "münchen.de",
            ],
            "title_words": ["nurse"],
            "exclude_words": ["agency"],
            "searches": ["nurse {grad_year}"],
        },
    )
    save_settings(changed, path)
    assert load_settings(path) == changed
    assert changed.schedule.times == ("08:30", "14:00")


def test_failed_save_leaves_no_temp_file(tmp_path, monkeypatch):
    def refuse(*_):
        raise OSError("locked")

    monkeypatch.setattr("os.replace", refuse)
    path = tmp_path / "config.toml"
    with pytest.raises(OSError, match="locked"):
        save_settings(DEFAULTS, path)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(("start", "end"), [("21:00", "23:00"), ("06:00", "08:00")])
def test_a_damaged_config_keeps_hours_that_only_fit_together(tmp_path, start, end):
    for hours in (f'start = "{start}"\nend = "{end}"', f'end = "{end}"\nstart = "{start}"'):
        path = tmp_path / "config.toml"
        text = f'[schedule]\nmode = "every"\n{hours}\n[run]\nsources = ["a;b"]\n'
        path.write_text(text, encoding="utf-8")
        schedule = load_repaired(path).schedule
        assert (schedule.mode, schedule.start, schedule.end) == ("every", start, end)


def test_a_save_over_a_damaged_config_keeps_every_good_value(tmp_paths, capsys):
    path = tmp_paths / "config.toml"
    path.write_text(
        '[schedule]\ntimes = ["07:15"]\n'
        '[run]\nmodel = "gpt"\nroles = ["nurse"]\n'
        '[applicant]\naccount_email = "sam@example.com"\nbase_resume = "base.docx"\n',
        encoding="utf-8",
    )
    assert main(["show", "--json"]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert (shown["missing"], shown["settings"]["run"]["roles"]) == ([], ["nurse"])
    assert main(["config", "set", "--per-run", "3"]) == 0
    saved = load_settings(path)
    applicant = (saved.applicant.account_email, saved.applicant.base_resume)
    assert applicant == ("sam@example.com", "base.docx")
    assert (saved.schedule.times, saved.run.roles, saved.run.per_run) == (("07:15",), ("nurse",), 3)
    assert saved.run.model == DEFAULTS.run.model
