"""Whether the runner speaks: read_aloud on and Voice set up."""

import pytest

from mail_digest.announce import speaks


@pytest.mark.parametrize(
    ("toml", "venv", "expected"),
    [
        (None, True, True),  # no file: default on
        ("[announce]\nread_aloud = true\n", True, True),
        ("[announce]\nread_aloud = false\n", True, False),
        ("[announce]\nread_aloud = true\n", False, False),  # Voice not set up
        (None, False, False),
        ("[announce]\nread_aloud = 'no'\n", True, True),  # bad value: default
        ("[announce\n", True, True),  # broken file: default
    ],
)
def test_it_speaks_only_with_read_aloud_on_and_voice_set_up(tmp_path, toml, venv, expected):
    config = tmp_path / "mail-digest.toml"
    if toml is not None:
        config.write_text(toml, encoding="utf-8")
    audiohub_venv = tmp_path / ".venv"
    if venv:
        audiohub_venv.mkdir()
    assert speaks(config, audiohub_venv) is expected
