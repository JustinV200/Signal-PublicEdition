"""Tests for keyforge.config.settings: reading keyforge.toml and the missing-model error."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from keyforge.config import CHECKPOINT_NAME, STATS_NAME, ConfigError, ModelFilesMissing, Settings
from keyforge.config import settings as settings_module
from keyforge.config.settings import DEFAULT_MODEL_DIR, load_settings


def test_load_settings_defaults_and_overrides(tmp_path: Path) -> None:
    assert load_settings(tmp_path / "absent.toml").model_dir == DEFAULT_MODEL_DIR

    config = tmp_path / "keyforge.toml"
    model_dir = tmp_path / "model"
    config.write_text(f"model_dir = '{model_dir}'\n", encoding="utf-8")
    settings = load_settings(config)
    assert settings.checkpoint_path == model_dir / CHECKPOINT_NAME
    assert settings.stats_path == model_dir / STATS_NAME

    config.write_text("passive_layers = ['mybar']\n", encoding="utf-8")
    assert load_settings(config).passive_layers == ("mybar",)

    for bad in ("model_path = 'x'\n", "passive_layers = 'mybar'\n"):
        config.write_text(bad, encoding="utf-8")
        with pytest.raises(ConfigError):
            load_settings(config)


def test_folders_in_the_file_are_used_as_written(tmp_path: Path) -> None:
    # A model and adapters kept somewhere else, such as a training checkout.
    config = tmp_path / "keyforge.toml"
    model_dir, users_dir = tmp_path / "training" / "Model", tmp_path / "training" / "users"
    config.write_text(f"model_dir = '{model_dir}'\nusers_dir = '{users_dir}'\n", encoding="utf-8")
    assert load_settings(config) == Settings(model_dir=model_dir, users_dir=users_dir)


def test_windows_default_is_under_local_app_data(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(settings_module, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert settings_module._default_home() == tmp_path / "keyforge"


@pytest.mark.parametrize(
    "present", [[], [CHECKPOINT_NAME], [STATS_NAME], [CHECKPOINT_NAME, STATS_NAME]]
)
def test_require_model_files(tmp_path: Path, present: list[str]) -> None:
    for name in present:
        (tmp_path / name).write_text("x")
    settings = Settings(model_dir=tmp_path)
    if len(present) == 2:
        settings.require_model_files()  # both there: no error
        return
    with pytest.raises(ModelFilesMissing) as caught:
        settings.require_model_files()
    # One line that names the folder to put the files in.
    message = str(caught.value)
    assert "\n" not in message
    assert str(tmp_path) in message
