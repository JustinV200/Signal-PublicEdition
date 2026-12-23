"""static_version: the stamp board.js reloads on, so the kiosk never keeps running stale
page code (the "old night sky" a days-old kiosk page showed)."""

import os
from pathlib import Path

from whiteboard.display.scene import SceneStore
from whiteboard.display.server import STATIC_DIR, BoardController
from whiteboard.display.server.static_files import static_version


def test_static_version_changes_only_when_a_file_does(tmp_path: Path) -> None:
    (tmp_path / "night").mkdir()
    sky = tmp_path / "night" / "sky.js"
    sky.write_text("old sky", encoding="utf-8")
    before = static_version(tmp_path)
    assert static_version(tmp_path) == before

    sky.write_text("new sky", encoding="utf-8")
    # The mtime can be too coarse to move between two quick writes; make sure it does.
    os.utime(sky, ns=(1, sky.stat().st_mtime_ns + 1))
    assert static_version(tmp_path) != before


def test_scene_messages_carry_the_static_version(tmp_path: Path) -> None:
    board = BoardController(SceneStore(tmp_path / "scene.json"))
    assert board.scene_message()["static_version"] == static_version(STATIC_DIR)
