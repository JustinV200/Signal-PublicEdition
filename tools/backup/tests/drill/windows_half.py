"""The Windows half of the drill's step 5: the made-up PC, backed up here to a folder.

    uv run --project tools/backup --frozen python <this file> OUT RESTIC

OUT must be new. It gets `pc/` (the made-up PC), and `copy/` to take to the Linux machine:
the target folder, the remotes, the key and what to expect. RESTIC is the pinned restic.exe.
Nothing outside OUT is backed up: both override variables point into it.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import fixture

from signal_backup.engine.pins import PINS


def main(out: Path, restic: Path) -> None:
    out.mkdir(parents=True)  # fails if it's there: we only ever write into a new folder
    pc, copy = out / "pc", out / "copy"
    fixture.build(pc)
    signal = pc / "code" / "Signal"
    state = signal / "tools" / "backup" / ".state"
    environment = {
        **os.environ,
        "SIGNAL_BACKUP_REPO_ROOT": str(signal),
        "SIGNAL_BACKUP_HOME": str(pc / "home"),
    }

    def backup(*args: str) -> None:
        command = [sys.executable, "-m", "signal_backup", *args]
        subprocess.run(command, env=environment, check=True)

    # The pinned program, already downloaded and checked, so nothing is fetched.
    (state / "bin").mkdir(parents=True)
    shutil.copy(restic, state / "bin" / "restic.exe")
    (state / "bin" / "restic.sha").write_text(PINS["restic"].digest, encoding="ascii")
    (copy / "target").mkdir(parents=True)
    writer = subprocess.Popen(
        [sys.executable, fixture.__file__, "writer", str(signal / fixture.DATABASE)],
        stdout=subprocess.PIPE,
    )
    try:
        writer.stdout.readline()
        backup("init")
        backup("target", "set", "folder", str(copy / "target"))
        backup("run")
        fixture.expect(pc, copy / "expect.json")
    finally:
        writer.kill()
        writer.wait()
    shutil.copy(state / "key.txt", copy / "key.txt")
    shutil.copytree(pc / "remotes", copy / "remotes")
    print(f"copy {copy} to the other machine")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
