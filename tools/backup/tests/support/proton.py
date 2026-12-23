"""Point the backup at the fake Proton CLI."""

import sys
from pathlib import Path

from signal_backup import proc

FAKE = Path(__file__).with_name("fake_proton.py")


def use_fake_proton(monkeypatch, tmp_path: Path) -> Path:
    """Make the fake CLI runnable, over a drive in `tmp_path`.

    Returns:
        The fake drive.
    """
    real_run = proc.run_program

    def run(argv, **options):
        # A .py file can't be started directly on Windows.
        if Path(argv[0]) == FAKE:
            argv = [sys.executable, *argv]
        return real_run(argv, **options)

    monkeypatch.setattr(proc, "run_program", run)
    home = tmp_path / "proton"
    for name in ("my-files", "trash"):
        (home / "drive" / name).mkdir(parents=True)
    monkeypatch.setenv("FAKE_PROTON_HOME", str(home))
    return home / "drive"
