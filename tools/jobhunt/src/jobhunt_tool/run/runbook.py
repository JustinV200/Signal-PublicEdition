"""A Linux run's copy of the runbook, with the Windows commands swapped for Linux ones.

The runbook in life/ is never edited. A run refuses to start while the copy, or profile.md put
through the same swaps, still holds a Windows command.
"""

import os
import re
from pathlib import Path

from jobhunt_tool.errors import Refused

# How the copy calls jobhunt.
JH = "uv run --project tools/jobhunt --frozen --no-sync jobhunt"
_JOB_SEARCH = "life/areas/job-search"
_WINDOWS_FOLDER = "life\\areas\\job-search\\"
_HEADER = (
    "> This is this run's copy of life/areas/job-search/runbook.md, with the commands for this "
    "Linux PC. Never edit it. (1) Commands run in bash. (2) Start every resume-tailor and "
    'resume-reviewer prompt with "On this PC the repo is at `{root}`/." (3) Where '
    "profile.md says `tools/jobhunt/account.ps1`, use `JH account`.\n\n"
)

_USE_COMMAND = re.compile(r"Use `-Command` exactly like this:.*?one joined string\. ?")
_SCAN = re.compile(
    r'`powershell[^`"]*-Command "& \.\\tools\\jobhunt\\scan-boards\.ps1 (?P<args>[^`]*?)"`'
)
_STORED_HOSTS = re.compile(
    r"with this PowerShell tool command \(never Read the file\): `[^`]*accounts\.json[^`]*`"
)
_FILE_CALL = re.compile(
    r"powershell -NoProfile -ExecutionPolicy Bypass -File (?:[A-Za-z]:\\[^\s`]*?\\)?"
    r"tools\\jobhunt\\(account|tailor-resume)\.ps1"
)
_DRIVE_PATH = re.compile(r"[A-Za-z]:\\(?:[^\\\s`]+\\)*?Signal\\(?P<rest>[^\s`)\]]*)")
_SCRIPT = re.compile(r"(?:tools/jobhunt/)?\b(run|account|tailor-resume|scan-boards)\.ps1")
# A Markdown link to a relative target (no scheme, not absolute, not an anchor).
_LINK = re.compile(r"\]\((?![A-Za-z][\w+.-]*:|/|#)(?P<target>[^)\s]+)\)")

# Windows things that may not appear anywhere.
_ANYWHERE = re.compile(
    r"powershell|\.ps1|[a-z]:\\|\w+\\\w+\\|\$env:|%[a-z_]\w*%|cmd\s*/c", re.IGNORECASE
)
_VERBS = (
    "Add|Clear|ConvertFrom|ConvertTo|Copy|Disable|Enable|Export|ForEach|Format|Get|Import|"
    "Invoke|Join|Measure|Move|New|Out|Read|Register|Remove|Rename|Resolve|Select|Set|Sort|Split|"
    "Start|Stop|Test|Unregister|Wait|Where|Write"
)
# Also not inside backticks. The lookarounds keep names like New-Grad-Jobs out.
_IN_CODE = re.compile(rf"\\|(?<![\w-])(?:{_VERBS})-[A-Za-z]+(?![\w-])")
_CODE_SPAN = re.compile(r"`([^`]*)`")


def _scan_command(match: re.Match) -> str:
    # bash takes space-separated lists; the folder is the only path in the arguments.
    args = match["args"].replace("','", "' '")
    return f"`{JH} scan-boards {args.replace(_WINDOWS_FOLDER, _JOB_SEARCH + '/')}`"


def linux_text(text: str, repo_root: Path, copy_path: Path) -> str:
    """`text` with each Windows command and path swapped, in the plan's order."""
    root = repo_root.as_posix()
    text = _USE_COMMAND.sub("", text)
    text = _SCAN.sub(_scan_command, text)
    hosts = f"with this command (never Read the file): `{JH} account -Hosts`"
    text = _STORED_HOSTS.sub(lambda _: hosts, text)
    text = _FILE_CALL.sub(lambda m: f"{JH} {m[1]}", text)
    text = _DRIVE_PATH.sub(lambda m: f"{root}/" + m["rest"].replace("\\", "/"), text)
    text = text.replace('"account.ps1 password"', '"job account password"')
    text = _SCRIPT.sub(lambda m: f"{JH} {m[1]}", text)
    text = text.replace(_WINDOWS_FOLDER + "resume\\", f"{_JOB_SEARCH}/resume/")
    text = text.replace("resume\\tailored\\", "resume/tailored/")
    text = text.replace(f"{root}/{_JOB_SEARCH}/runbook.md", copy_path.as_posix())
    text = text.replace("and profile.md in that folder", f"and {root}/{_JOB_SEARCH}/profile.md")
    return _LINK.sub(lambda m: f"]({_absolute(repo_root, m['target'])})", text)


def _absolute(repo_root: Path, target: str) -> str:
    """A link target relative to the runbook's folder, made absolute."""
    path = Path(os.path.normpath(repo_root / _JOB_SEARCH / target)).as_posix()
    return path + "/" if target.endswith("/") else path


def windows_leftovers(text: str) -> list[int]:
    """The numbers of the lines still holding something only Windows can run."""
    found = []
    for number, line in enumerate(text.splitlines(), start=1):
        # The scan command's regexes are full of backslashes, which bash takes as they are.
        line = _CODE_SPAN.sub(lambda m: "" if m[1].startswith(f"{JH} scan-boards ") else m[0], line)
        in_code = any(_IN_CODE.search(span) for span in _CODE_SPAN.findall(line))
        if in_code or _ANYWHERE.search(line):
            found.append(number)
    return found


def write_runbook_copy(repo_root: Path, copy_path: Path) -> None:
    """Write this run's copy of the runbook.

    Raises Refused, naming file and lines, when a Windows command is left; OSError when a file
    can't be read or written.
    """
    texts = {}
    for name in ("runbook.md", "profile.md"):
        source = (repo_root / _JOB_SEARCH / name).read_text(encoding="utf-8-sig")
        texts[name] = linux_text(source, repo_root, copy_path)
        lines = windows_leftovers(texts[name])
        if lines:
            numbers = ", ".join(map(str, lines))
            raise Refused(f"{_JOB_SEARCH}/{name} still has Windows commands on line {numbers}")
    copy_path.parent.mkdir(parents=True, exist_ok=True)
    header = _HEADER.format(root=repo_root.as_posix())
    copy_path.write_text(header + texts["runbook.md"], encoding="utf-8", newline="\n")
