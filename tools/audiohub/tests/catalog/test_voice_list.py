"""Tests for the voice catalogue: it reads names from the voice file's zip directory."""

import zipfile
from pathlib import Path

from audiohub.catalog import list_voices


def test_lists_voices_sorted_with_accent_and_gender(tmp_path: Path) -> None:
    path = tmp_path / "voices.bin"
    with zipfile.ZipFile(path, "w") as archive:
        for name in ("bm_george", "af_heart", "ff_siwis", "bf_emma", "notes.txt", "bad name"):
            archive.writestr(f"{name}.npy" if "." not in name else name, b"")
    voices = list_voices(path)
    assert voices is not None
    # British first (female before male), then American, then the rest; junk skipped.
    assert [(v.id, v.name, v.accent, v.gender) for v in voices] == [
        ("bf_emma", "Emma", "British English", "female"),
        ("bm_george", "George", "British English", "male"),
        ("af_heart", "Heart", "American English", "female"),
        ("ff_siwis", "Siwis", "French", "female"),
    ]


def test_a_missing_file_is_none(tmp_path: Path) -> None:
    assert list_voices(tmp_path / "absent.bin") is None
