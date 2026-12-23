"""Writing a pin: only the daemon's entry, only while the page showed the same file."""

import json
from pathlib import Path

import pytest

from signal_console.models import ChoiceRefused, remove_pin, write_pin

MODEL = "local/a-heretic"
ENTRY = {"uploader": "u", "digest": "", "files": [{"path": "u/r/m.gguf", "sha256": "abc"}]}


def _write(path: Path, entry: dict = ENTRY, sha: object = "abc", uploader: object = "") -> None:
    lock = path.parent / "models.lock"
    write_pin(path, MODEL, entry, sha256=sha, uploader=uploader, lock=lock)


def _table(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))["abliterated"]


def test_pin_is_saved_and_removed_with_its_version_switch(tmp_path: Path) -> None:
    path = tmp_path / "model-settings.json"
    _write(path)
    assert _table(path)["pins"] == {MODEL: ENTRY}

    content = json.loads(path.read_text(encoding="utf-8"))
    content["abliterated"]["variant"] = {"local/a": MODEL, "local/b": "local/other"}
    path.write_text(json.dumps(content), encoding="utf-8")
    remove_pin(path, MODEL, lock=tmp_path / "models.lock")

    assert _table(path) == {"pins": {}, "variant": {"local/b": "local/other"}}


@pytest.mark.parametrize("sha", ["other", None, ""])
def test_another_file_than_the_page_showed_refused(tmp_path: Path, sha: object) -> None:
    with pytest.raises(ChoiceRefused):
        _write(tmp_path / "model-settings.json", sha=sha)


def test_uploader_typed_only_when_the_server_names_none(tmp_path: Path) -> None:
    path = tmp_path / "model-settings.json"
    unnamed = ENTRY | {"uploader": ""}
    for bad in ("", "  ", "a\nb", 3):
        with pytest.raises(ChoiceRefused):
            _write(path, unnamed, uploader=bad)
    _write(path, unnamed, uploader=" maker ")
    assert _table(path)["pins"][MODEL]["uploader"] == "maker"
    _write(path, uploader="someone else")
    assert _table(path)["pins"][MODEL]["uploader"] == "u"
