"""Tests for OpenRGB.exe's command line through cmd.exe (a stand-in batch file, not OpenRGB)."""

import subprocess
import sys
from pathlib import Path

import pytest

from sleepmode.lighting import openrgb_cli

if sys.platform != "win32":
    pytest.skip("cmd.exe command lines", allow_module_level=True)

# Writes its arguments next to itself, so the test sees what cmd.exe really ran.
ECHO_ARGS_BAT = '@echo %*> "%~dp0args.txt"\r\n'
# Taken at import, before the guard (support/guard.py) replaces it for each test.
REAL_POPEN = subprocess.Popen


def test_a_path_with_an_ampersand_runs_and_one_with_a_percent_is_refused(
    tmp_path: Path, monkeypatch
) -> None:
    guarded = subprocess.Popen

    def only_the_stand_in(args, *rest, **options):
        # cmd.exe runs for this test's own batch file and nothing else.
        kind = REAL_POPEN if str(tmp_path) in str(args) else guarded
        return kind(args, *rest, **options)

    monkeypatch.setattr(subprocess, "Popen", only_the_stand_in)
    folder = tmp_path / "R&D"  # unquoted, cmd.exe would split the line at the &
    folder.mkdir()
    exe_path = folder / "OpenRGB.bat"
    exe_path.write_text(ECHO_ARGS_BAT, encoding="ascii")

    openrgb_cli._run_cli(exe_path, ("-sp", "sleepmode-before"))

    assert (folder / "args.txt").read_text(encoding="ascii").strip() == "-sp sleepmode-before"
    # cmd.exe expands %NAME% even inside quotes, so such a path can't be run safely.
    with pytest.raises(OSError, match="%"):
        openrgb_cli._command_line(Path(r"C:\100%\OpenRGB.exe"), ())
