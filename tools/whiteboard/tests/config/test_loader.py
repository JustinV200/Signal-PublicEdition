"""Tests for whiteboard.config: the example file matches the code defaults, bad values fail."""

from dataclasses import replace

import pytest

from whiteboard.config import TOOL_ROOT, ConfigError, Settings, load_settings, settings_from_dict


def test_example_file_matches_code_defaults() -> None:
    assert load_settings(TOOL_ROOT / "whiteboard.example.toml") == Settings()


def test_override_keeps_other_defaults() -> None:
    settings = settings_from_dict({"display": {"port": 9000}})
    assert settings.display.port == 9000
    assert settings.display.name_match == ""


def test_one_pcs_projector_place_and_labels_come_from_the_file(tmp_path) -> None:
    # A PC's own values replace exactly these five defaults; the rest stay as they are.
    config = tmp_path / "whiteboard.toml"
    config.write_text(
        '[display]\nname_match = "ACME-9"\n'
        '[idle]\nplace = "Shelbyville"\nlat = 12.5\nlon = -45.25\n'
        'tag_labels = ["senior-project=Sr Proj", "cs-101=CS 101"]\n',
        encoding="utf-8",
    )
    default = Settings()
    assert load_settings(config) == replace(
        default,
        display=replace(default.display, name_match="ACME-9"),
        idle=replace(
            default.idle,
            place="Shelbyville",
            lat=12.5,
            lon=-45.25,
            tag_labels=("senior-project=Sr Proj", "cs-101=CS 101"),
        ),
    )


@pytest.mark.parametrize(
    "data",
    [
        {"display": {"port": 0}},
        {"camera": {"backend": "v4l2"}},
        {"watcher": {"sample_s": "fast"}},
        {"display": {"nope": 1}},
        {"projector": {}},
    ],
)
def test_bad_values_raise_config_error(data: dict) -> None:
    with pytest.raises(ConfigError):
        settings_from_dict(data)
