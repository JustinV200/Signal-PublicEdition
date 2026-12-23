"""No console Python starts a process detached: it leaves windows open on the owner's screen.

A venv's python.exe is a launcher. Detached, it has no console, so the real Python it starts
opens a visible one.
"""

from pathlib import Path

CONSOLE_ROOT = Path(__file__).resolve().parents[1]
# Joined here so that this file doesn't match its own search.
BANNED_FLAG = "DETACHED" + "_PROCESS"


def test_no_python_file_starts_a_detached_process():
    offenders = [
        str(path.relative_to(CONSOLE_ROOT))
        for folder in ("src", "tests")
        for path in (CONSOLE_ROOT / folder).rglob("*.py")
        if BANNED_FLAG in path.read_text(encoding="utf-8")
    ]
    assert not offenders, (
        f"{offenders} use {BANNED_FLAG}, which opens visible console windows. "
        "Use subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP instead."
    )
