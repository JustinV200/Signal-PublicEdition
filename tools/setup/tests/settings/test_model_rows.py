"""Model settings: the schema rules, listing them, and setting one in a file not made yet."""

import json
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from signal_setup import progress, registry, settings
from signal_setup.cli import config
from signal_setup.settings import schema

RepoFile = Callable[[str], Path]  # the conftest `repo_file` fixture
MODEL_FILE = "tools/mail-digest/mail-digest.toml"
MODEL_EXAMPLE = "tools/mail-digest/mail-digest.example.toml"


@pytest.mark.parametrize(
    ("extra", "choices"),
    [
        ({"is_model": True}, schema.MODEL_CHOICES),
        (
            {"is_model": True, "choices": ["opus", "haiku"], "recommended": "opus"},
            ("opus", "haiku"),
        ),
        ({"is_model": True, "choices": ["haiku", "gpt"]}, ValueError),
        ({"is_model": True, "type": "int"}, ValueError),
        ({"choices": ["sonnet"], "recommended": "opus"}, ValueError),
    ],
)
def test_model_rows(extra: dict, choices: object) -> None:
    raw = {"key": "k", "file": "f.toml", "type": "str", **extra}
    if choices is ValueError:
        with pytest.raises(ValueError, match="bad choices"):
            schema._setting(raw, {"f.toml": ""})
    else:
        assert schema._setting(raw, {"f.toml": ""}).choices == choices


def test_set_creates_a_missing_example_backed_file(tmp_path: Path, repo_file: RepoFile) -> None:
    """The model files of mail-digest, sessions and scheduler have no setup step to make them."""
    (tmp_path / MODEL_EXAMPLE).parent.mkdir(parents=True)
    shutil.copyfile(repo_file(MODEL_EXAMPLE), tmp_path / MODEL_EXAMPLE)
    # A refused value with the file absent makes no file.
    assert config.set_settings(tmp_path, "mail-digest", ["models.digest=gpt-6"]) == 1
    assert not (tmp_path / MODEL_FILE).exists()
    assert config.set_settings(tmp_path, "mail-digest", ["models.digest=opus"]) == 0
    written = (tmp_path / MODEL_FILE).read_text("utf-8")
    assert 'digest = "opus"' in written and 'checker = "sonnet"' in written


def test_list_shows_model_fields_and_a_missing_model_file_is_not_a_placeholder(
    tmp_path: Path, repo_file: RepoFile, capsys: pytest.CaptureFixture[str]
) -> None:
    for file in settings.load("mail-digest").files:  # --list reads every file's defaults
        if file.example:
            (tmp_path / file.example).parent.mkdir(parents=True, exist_ok=True)
            # Only the model example matters here; the others may be absent from this checkout.
            source = repo_file(MODEL_EXAMPLE) if file.example == MODEL_EXAMPLE else None
            if source:
                shutil.copyfile(source, tmp_path / file.example)
            else:
                (tmp_path / file.example).write_text("", encoding="utf-8")
    config.list_settings(tmp_path, "mail-digest")
    rows = {row["id"]: row for row in json.loads(capsys.readouterr().out)}
    digest = rows["models.digest"]
    assert (digest["is_model"], digest["recommended"], digest["value"]) == (True, "sonnet", None)
    assert digest["default"] == "sonnet"
    assert not [i for i in rows if i.endswith(": missing") and "mail-digest.toml" in i]
    # The model file's absence leaves the tool's setup status alone.
    tool = registry.by_id("mail-digest")
    assert not [
        i
        for i in settings.tool_leftovers(tmp_path, tool, progress.load(tmp_path))
        if "mail-digest.toml" in i
    ]


def test_the_news_feed_can_be_emptied_but_other_text_settings_cant(
    tmp_path: Path, repo_file: RepoFile
) -> None:
    (tmp_path / MODEL_EXAMPLE).parent.mkdir(parents=True)
    shutil.copyfile(repo_file(MODEL_EXAMPLE), tmp_path / MODEL_EXAMPLE)
    news = next(s for s in settings.load("mail-digest").settings if s.id == "news.feed")
    assert settings.store.default(tmp_path, settings.load("mail-digest"), news).startswith(
        "https://"
    )
    assert config.set_settings(tmp_path, "mail-digest", ["news.feed="]) == 0
    assert 'feed = ""' in (tmp_path / MODEL_FILE).read_text("utf-8")
    assert config.set_settings(tmp_path, "mail-digest", ["models.digest="]) == 1


@pytest.mark.parametrize("extra", [{"type": "list"}, {"choices": ["a"]}, {"required": True}])
def test_only_a_plain_text_setting_may_allow_empty(extra: dict) -> None:
    raw = {"key": "k", "file": "f.toml", "type": "str", "allow_empty": True, **extra}
    with pytest.raises(ValueError, match="bad choices"):
        schema._setting(raw, {"f.toml": ""})
