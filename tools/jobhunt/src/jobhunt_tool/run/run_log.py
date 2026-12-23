"""One run's log file in .logs/: our timestamped lines, with claude's output between them."""

import re
from datetime import datetime
from pathlib import Path

from jobhunt_tool.run.log_lines import END_WORDS

LOG_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}-\d{6}\.log$")


def new_log(folder: Path) -> "RunLog":
    """The log of a run starting now: <yyyy-mm-dd-HHMMSS>.log, as run.ps1 names them."""
    return RunLog(folder / f"{datetime.now():%Y-%m-%d-%H%M%S}.log")


def newest_logs(folder: Path) -> list[Path]:
    """The run logs, newest first (names are timestamps). Empty with no folder."""
    if not folder.is_dir():
        return []
    return sorted((p for p in folder.iterdir() if LOG_NAME.match(p.name)), reverse=True)


def read_log(path: Path) -> str:
    """A log's text. run.ps1 starts its file with a BOM, and claude may print any bytes."""
    return path.read_text(encoding="utf-8-sig", errors="replace")


class RunLog:
    """Appends lines to one log. Raises OSError when it can't be written."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.has_ended = False

    def write(self, message: str) -> None:
        """Append `<time> message` on its own line."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        line = f"{datetime.now():%Y-%m-%dT%H:%M:%S} {message}\n".encode()
        with self.path.open("a+b") as handle:
            # claude's output may not end with a newline, and status reads whole lines.
            if handle.seek(0, 2):
                handle.seek(-1, 2)
                if handle.read(1) != b"\n":
                    line = b"\n" + line
            handle.write(line)

    def end(self, code: object) -> None:
        """The run's end line, written once."""
        if not self.has_ended:
            self.write(f"{END_WORDS} {code}")
            self.has_ended = True
