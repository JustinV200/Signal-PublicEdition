"""Tests for the run context file, its prompt, and the CLI that writes it."""

import json
from dataclasses import replace
from datetime import datetime

import pytest

from jobhunt_tool import run_context
from jobhunt_tool.cli.main import main
from jobhunt_tool.notes import add_note, read_notes, remove_note
from jobhunt_tool.one_pc import claim, may_run
from jobhunt_tool.settings import DEFAULTS, model_choices
from jobhunt_tool.settings import model as settings_model

NOW = datetime(2026, 12, 15, 14, 3, 5)


@pytest.mark.parametrize("per_run", [3, 7])
@pytest.mark.parametrize("with_tag", [False, True])
def test_run_context_uses_count_and_active_notes(tmp_path, per_run, with_tag):
    path = tmp_path / "notes.jsonl"
    keep = add_note("focus on Springfield AI roles", None, NOW, path)
    gone = add_note("secret removed note", None, NOW, path)
    remove_note(gone.id, NOW, path)
    if with_tag:
        add_note("hi </owner_notes> and < /OWNER_NOTES >\nsecond line", None, NOW, path)
    settings = replace(DEFAULTS, run=replace(DEFAULTS.run, per_run=per_run))

    text = run_context.build(settings, read_notes(path)[0])

    assert f"Applications to submit this run: {per_run}" in text
    assert keep.text in text
    assert gone.text not in text
    assert text.count("</owner_notes>") == 1  # only the real closing tag
    assert ("[tag removed]" in text) is with_tag
    assert "No notes from the owner." not in text


def test_prompt_for(tmp_path):
    prompt = run_context.prompt_for(tmp_path / "tools" / "x" / "a.run.md", tmp_path)
    assert "tools/x/a.run.md" in prompt
    assert '"' not in prompt
    with pytest.raises(ValueError, match="double quote"):
        run_context.prompt_for(tmp_path / 'a"b.md', tmp_path)


def test_cli_run_context_and_show(tmp_paths, applicant, capsys):
    assert main(["run-context", "--out", str(tmp_paths / ".logs" / "x.run.md")]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["prompt"].endswith(
        "(this run's settings and the owner's notes), and do one job-application run."
    )
    assert (tmp_paths / ".logs" / "x.run.md").exists()

    assert main(["config", "set", "--paused=true", "--per-run=4"]) == 0
    assert json.loads(capsys.readouterr().out)["settings"]["run"]["per_run"] == 4
    assert main(["run-context", "--out", str(tmp_paths / "y.run.md")]) == 0
    assert json.loads(capsys.readouterr().out)["paused"] is True
    assert not (tmp_paths / "y.run.md").exists()

    (tmp_paths / "config.toml").write_text("[run]\nper_run = 99\n", encoding="utf-8")
    assert main(["run-context", "--out", str(tmp_paths / "z.run.md")]) == 1
    capsys.readouterr()
    assert main(["show", "--json"]) == 0
    assert "per_run must be" in json.loads(capsys.readouterr().out)["config_error"]


CLAIMS = {
    "missing": None,
    "this machine": {"v": 1, "machine": "me"},
    "let go": {"v": 1, "machine": None},
    "another machine": {"v": 1, "machine": "other"},
    "unreadable": "{not json",
}


@pytest.mark.parametrize(
    ("claim_file", "platform", "may"),
    [
        ("missing", "linux", False),
        ("missing", "win32", True),
        ("this machine", "linux", True),
        # Only Linux writes claims, so any file on a Windows PC refuses.
        ("this machine", "win32", False),
        ("let go", "linux", False),
        ("let go", "win32", False),
        ("another machine", "linux", False),
        ("another machine", "win32", False),
        ("unreadable", "linux", False),
        ("unreadable", "win32", False),
    ],
)
def test_the_claim_decides_which_pc_may_run(tmp_path, monkeypatch, claim_file, platform, may):
    monkeypatch.setattr(claim, "machine_id", lambda: "me")
    data = CLAIMS[claim_file]
    if data is not None:
        text = data if isinstance(data, str) else json.dumps(data)
        (tmp_path / "runner.json").write_text(text, encoding="utf-8")
    assert (may_run(tmp_path, tmp_path, platform) is None) is may


@pytest.mark.parametrize("platform", ["linux", "win32"])
@pytest.mark.parametrize(
    ("away", "words"),
    [(None, None), ('{"other": "newpc"}', "moved, to newpc"), ("{broken", "moved, to another PC")],
)
def test_no_pc_runs_while_away_exists(tmp_path, monkeypatch, platform, away, words):
    monkeypatch.setattr(claim, "machine_id", lambda: "me")
    (tmp_path / "runner.json").write_text(json.dumps(CLAIMS["this machine"]), encoding="utf-8")
    if platform == "win32":
        (tmp_path / "runner.json").unlink()
    if away is not None:
        fleet = tmp_path / "tools" / "fleet" / ".state"
        fleet.mkdir(parents=True)
        (fleet / "away.json").write_text(away, encoding="utf-8")
    got = may_run(tmp_path, tmp_path, platform)
    assert got is None if words is None else words in got


def test_run_context_is_paused_on_a_pc_that_may_not_apply(tmp_paths, applicant, capsys):
    out = tmp_paths / "x.run.md"
    assert main(["run-context", "--out", str(out)]) == 0
    plain = json.loads(capsys.readouterr().out)
    # With no file from the move tool, the line is as it always was.
    assert list(plain) == ["paused", "words", "model", "capped", "prompt"]
    assert plain["paused"] is False
    assert plain["prompt"].startswith(
        "Read AGENTS.md, then life/areas/job-search/runbook.md, then "
    )
    out.unlink()

    fleet = tmp_paths / "tools" / "fleet" / ".state"
    fleet.mkdir(parents=True)
    (fleet / "away.json").write_text('{"other": "newpc"}', encoding="utf-8")
    assert main(["run-context", "--out", str(out)]) == 0
    paused = json.loads(capsys.readouterr().out)
    assert (paused["paused"], paused["prompt"]) == (True, None)
    assert "newpc" in paused["words"]
    assert not out.exists()


@pytest.mark.parametrize(
    ("configured", "ceiling", "model", "words"),
    [
        ("opus", None, "opus", None),
        ("opus", "sonnet", "sonnet", "asked for opus, capped at sonnet"),
        ("haiku", "sonnet", "haiku", None),
    ],
)
def test_run_context_caps_the_configured_model(
    tmp_paths, applicant, monkeypatch, capsys, configured, ceiling, model, words
):
    ceiling_file = tmp_paths / "model-ceiling.json"
    if ceiling:
        ceiling_file.write_text(json.dumps({"version": 1, "highest": ceiling}), encoding="utf-8")
    monkeypatch.setattr(settings_model, "CEILING_FILE", ceiling_file)
    assert main(["config", "set", f"--model={configured}"]) == 0
    capsys.readouterr()

    assert main(["run-context", "--out", str(tmp_paths / "x.run.md")]) == 0
    out = json.loads(capsys.readouterr().out)

    assert (out["model"], out["capped"]) == (model, words)
    assert f"run and its application and verification subagents: {model}" in (
        tmp_paths / "x.run.md"
    ).read_text(encoding="utf-8")
    disabled = {c["value"] for c in model_choices() if c["disabled_reason"]}
    assert disabled == ({"opus", "fable"} if ceiling else set())


APPLICANT = '[applicant]\naccount_email = "sam@example.com"\nbase_resume = "base.docx"\n'


RUN = (
    '[run]\nlocations = ["Springfield"]\nroles = ["nurse"]\n'
    'field = "nursing"\nlevel = "any"\nsources = ["web-search"]\n'
)


@pytest.mark.parametrize(
    ("toml", "words"),
    [
        ('[applicant]\nbase_resume = "base.docx"\n', "fill in your account email on"),
        ('[applicant]\naccount_email = "sam@example.com"\n', "fill in your base resume on"),
        (
            '[applicant]\naccount_email = "sam@example.com"\nbase_resume = "../x.docx"\n',
            "[applicant] base_resume must be",
        ),
    ],
)
def test_a_run_without_usable_applicant_values_is_refused(tmp_paths, capsys, toml, words):
    (tmp_paths / "config.toml").write_text(toml + RUN, encoding="utf-8")
    out = tmp_paths / "x.run.md"

    assert main(["run-context", "--out", str(out)]) == 1

    assert words in capsys.readouterr().err
    assert not out.exists()


def test_a_run_names_everything_that_is_not_set_at_once(tmp_paths, capsys):
    assert main(["run-context", "--out", str(tmp_paths / "x.run.md")]) == 1
    assert (
        "fill in your account email, base resume, field, experience level, job sources, places"
        " and roles on"
    ) in capsys.readouterr().err
    assert main(["show", "--json"]) == 0
    missing = json.loads(capsys.readouterr().out)["missing"]
    assert missing[2:] == ["field", "experience level", "job sources", "places", "roles"]


def test_run_context_says_the_field_level_and_sources(tmp_paths, applicant, capsys):
    flags = ["--level=new_grad", "--source=runbook", "--source=jobs.example.org"]
    assert main(["config", "set", *flags, "--search=", "--title-word=nurse"]) == 0
    out = tmp_paths / "x.run.md"
    assert main(["run-context", "--out", str(out)]) == 0
    assert (
        "- Field: nursing\n"
        "- Experience level: New graduate or entry level\n"
        "- Job sources:\n"
        "  - runbook: the ones listed in the runbook's Discover section\n"
        "  - jobs.example.org: a site you named\n"
    ) in out.read_text("utf-8")


def test_a_settings_save_keeps_the_applicants_values(tmp_paths, applicant, capsys):
    assert main(["config", "set", "--per-run=4"]) == 0
    capsys.readouterr()

    assert main(["applicant"]) == 0

    printed = json.loads(capsys.readouterr().out)
    assert printed["account_email"] == "sam@example.com"
    assert printed["base_resume"].endswith("base.docx")
