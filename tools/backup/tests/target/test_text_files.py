"""The two readable files in a PC's folder on Proton."""

from support.proton import FAKE, use_fake_proton

from signal_backup.target import open_target
from signal_backup.target.base import text_files


def test_proton_gets_the_current_text(tmp_path, monkeypatch):
    drive = use_fake_proton(monkeypatch, tmp_path)
    target = open_target("proton", "/my-files", "0123456789abcdef", FAKE)
    target.prepare("old-name")
    folder = drive / "my-files" / "signal-backup" / "0123456789abcdef"
    (folder / "HOW-TO-RESTORE.txt").write_text("last year's words", encoding="utf-8")

    target.prepare("new-name")

    for name, text in text_files("new-name").items():
        assert (folder / name).read_text(encoding="utf-8") == text
    assert target.pcs() == {"0123456789abcdef": "new-name"}
