"""Tests for the atomic JSON writer."""

import threading
from concurrent.futures import ThreadPoolExecutor

from signal_jsonstate import json_files, read_json_object, write_json_atomic, write_text_atomic


def test_write_creates_a_missing_state_folder(tmp_path) -> None:
    # Regression: the whiteboard's weather cache failed with "No such file or directory"
    # because its .state/idle folder didn't exist yet.
    path = tmp_path / ".state" / "idle" / "weather.json"
    write_json_atomic(path, {"temp_f": 51})
    assert read_json_object(path) == {"temp_f": 51}
    assert [p.name for p in path.parent.iterdir()] == ["weather.json"]  # no temp file left


def test_two_threads_saving_one_file_use_their_own_temp_files(tmp_path, monkeypatch):
    temps = set()
    both_here = threading.Barrier(2, timeout=10)

    def note_the_temp_file(temp, _path):
        temps.add(temp)
        both_here.wait()
        temp.unlink()

    monkeypatch.setattr(json_files, "_replace", note_the_temp_file)
    with ThreadPoolExecutor(2) as pool:
        saves = [pool.submit(write_text_atomic, tmp_path / "a.json", "{}") for _ in range(2)]
        for save in saves:
            save.result()
    assert len(temps) == 2
