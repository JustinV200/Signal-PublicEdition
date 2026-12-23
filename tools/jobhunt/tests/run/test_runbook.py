"""The runbook copy: each swap, and each kind of Windows command that stops a run."""

import sys
from pathlib import Path

import pytest

from jobhunt_tool import paths
from jobhunt_tool.run.runbook import JH, linux_text, windows_leftovers

ROOT = Path("/home/u/Signal")
COPY = ROOT / "tools/jobhunt/.logs/x.runbook.md"
R = "/home/u/Signal"
SCAN = (
    '`powershell -NoProfile -ExecutionPolicy Bypass -Command "& .\\tools\\jobhunt\\scan-boards.ps1 '
    "-Boards life\\areas\\job-search\\boards.csv -Locations 'a|\\bspringfield\\b','shelbyville'\"`"
)
HOSTS = (
    "with this PowerShell tool command (never Read the file): "
    "`(Get-Content C:\\src\\Signal\\tools\\jobhunt\\.state\\accounts.json | ConvertFrom-Json)`"
)
FILE = "powershell -NoProfile -ExecutionPolicy Bypass -File C:\\src\\Signal\\tools\\jobhunt\\"


@pytest.mark.parametrize(
    ("windows", "linux"),
    [
        (
            "Use `-Command` exactly like this: with `-File`, it passes one joined string. Go.",
            "Go.",
        ),
        (
            SCAN,
            f"`{JH} scan-boards -Boards life/areas/job-search/boards.csv "
            "-Locations 'a|\\bspringfield\\b' 'shelbyville'`",
        ),
        (HOSTS, f"with this command (never Read the file): `{JH} account -Hosts`"),
        (f"`{FILE}account.ps1 -Site <host>`", f"`{JH} account -Site <host>`"),
        (f"`{FILE}tailor-resume.ps1 -List`", f"`{JH} tailor-resume -List`"),
        (
            "`powershell -NoProfile -ExecutionPolicy Bypass -File "
            "tools\\jobhunt\\tailor-resume.ps1 "
            "-Base life\\areas\\job-search\\resume\\<file> -List`",
            f"`{JH} tailor-resume -Base life/areas/job-search/resume/<file> -List`",
        ),
        ("`C:\\src\\Signal\\life\\`", f"`{R}/life/`"),
        ('as "account.ps1 password"', 'as "job account password"'),
        ("`tools/jobhunt/run.ps1` and account.ps1", f"`{JH} run` and {JH} account"),
        ("under `resume\\tailored\\`", "under `resume/tailored/`"),
        (
            "Read C:\\src\\Signal\\life\\areas\\job-search\\runbook.md now",
            f"Read {COPY.as_posix()} now",
        ),
        ("and profile.md in that folder", f"and {R}/life/areas/job-search/profile.md"),
        ("[p](profile.md)", f"[p]({R}/life/areas/job-search/profile.md)"),
        ("[a](../../../.claude/a.md)", f"[a]({R}/.claude/a.md)"),
        (
            "[r](resume/) [w](https://x.example/a)",
            f"[r]({R}/life/areas/job-search/resume/) [w](https://x.example/a)",
        ),
    ],
)
def test_each_windows_command_is_swapped(windows, linux):
    got = linux_text(windows, ROOT, COPY)
    assert got == linux
    assert windows_leftovers(got) == []


@pytest.mark.parametrize(
    "line",
    [
        "run PowerShell",
        "see tools/x.ps1",
        "open D:\\data",
        "in one\\two\\three",
        "set $env:HOME",
        "in %APPDATA%",
        "use cmd /c dir",
        "type `a\\b`",
        "call `Get-Content x`",
    ],
)
def test_a_windows_command_left_over_is_found(line):
    assert windows_leftovers(f"fine\n{line}") == [2]


@pytest.mark.parametrize(
    "line", ["zapplyjobs/New-Grad-Jobs-2027", "`New-Grad-Positions`", "q=New%20York%2C%20NY"]
)
def test_ordinary_names_are_not_leftovers(line):
    assert windows_leftovers(line) == []


@pytest.mark.skipif(sys.platform != "win32", reason="the owner's real files")
def test_the_real_runbook_and_profile_convert_completely():
    for name in ("runbook.md", "profile.md"):
        path = paths.REPO_ROOT / "life" / "areas" / "job-search" / name
        if not path.is_file():
            pytest.skip(f"no {name}")
        text = linux_text(path.read_text("utf-8-sig"), paths.REPO_ROOT, COPY)
        # Line numbers only: these files hold personal details.
        assert windows_leftovers(text) == [], name
