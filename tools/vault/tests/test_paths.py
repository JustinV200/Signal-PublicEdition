"""Where the vault keeps its files on each platform."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from vault import paths

HOME_DEFAULT = Path.home() / ".local" / "share" / "signal-vault"


@pytest.mark.parametrize(
    ("platform", "variable", "value", "expected"),
    [
        ("win32", "LOCALAPPDATA", "base", "base/signal-vault"),
        ("linux", "XDG_DATA_HOME", "absolute", "absolute/signal-vault"),
        ("linux", "XDG_DATA_HOME", None, HOME_DEFAULT),
        ("linux", "XDG_DATA_HOME", "relative/dir", HOME_DEFAULT),
    ],
    ids=["windows", "xdg", "unset", "relative"],
)
def test_data_dir(tmp_path, monkeypatch, platform, variable, value, expected):
    if value in ("base", "absolute"):
        value, expected = str(tmp_path), tmp_path / "signal-vault"
    monkeypatch.setattr(paths, "sys", SimpleNamespace(platform=platform))
    monkeypatch.delenv(variable, raising=False)
    if value is not None:
        monkeypatch.setenv(variable, value)

    assert paths.default_data_dir() == Path(expected)
