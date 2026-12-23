"""find_browser picks the first installed Chromium browser, in candidate order."""

import shutil
from pathlib import Path

import pytest

from signal_console.paths import find_browser


@pytest.mark.parametrize(
    ("installed", "expected"),
    [
        (["edge", "chrome"], "edge"),  # earlier candidate wins
        (["chrome"], "chrome"),  # a missing Edge is skipped
        ([], None),  # nothing: the caller falls back to webbrowser.open
    ],
)
def test_first_existing_path_wins(tmp_path, installed, expected) -> None:
    candidates = [tmp_path / "edge.exe", tmp_path / "chrome.exe"]
    for name in installed:
        (tmp_path / f"{name}.exe").write_text("")
    found = find_browser(candidates)
    assert found == (tmp_path / f"{expected}.exe" if expected else None)


def test_names_are_looked_up_on_path(monkeypatch) -> None:
    on_path = {"chromium": "/usr/bin/chromium"}
    monkeypatch.setattr(shutil, "which", on_path.get)
    assert find_browser(["microsoft-edge-stable", "chromium"]) == Path("/usr/bin/chromium")
    assert find_browser(["brave-browser"]) is None
