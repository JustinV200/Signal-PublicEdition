"""Reads applications.csv, the job run's record of every job it touched."""

import csv
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from job_notices.text import one_line

# Tags the run puts in a row's notes (runbook section 5).
_PREF = re.compile(r"\[pref:\s*([^\]]+)\]", re.I)
_PAY = re.compile(r"\[pay:\s*([^\]]*)\]", re.I)
_RECORD = re.compile(r"record:\s*(applications/[\w.\-]+\.md)", re.I)
_BOILERPLATE = re.compile(r"record:\s*(?:applications/[\w.\-]+\.md|none(?: \([^)]*\))?);?\s*", re.I)
_CLOSED = re.compile(r"posting (?:is )?closed|no longer accepting", re.I)
# Finished, dropped, or already in the owner's hands: nothing left for him to complete.
_DONE = {"applied", "approved", "rejected"}


@dataclass(frozen=True)
class Job:
    """One row of applications.csv. `day` is None when its date can't be read."""

    day: date | None
    company: str
    title: str
    location: str
    url: str
    status: str
    notes: str

    @property
    def key(self) -> str:
        """The same job however its row is later edited."""
        return re.sub(r"[^a-z0-9|]", "", f"{self.company}|{self.title}".lower())

    @property
    def preferred(self) -> str:
        """The preferred kind(s) the run tagged it with, or ''."""
        found = _PREF.search(self.notes)
        value = one_line(found[1], 60) if found else ""
        return "" if value.lower() in {"none", "no"} else value

    @property
    def top_pay(self) -> int:
        """The top of the tagged yearly pay range, or 0 when it isn't listed."""
        found = _PAY.search(self.notes)
        amounts = re.findall(r"\d+", found[1].replace(",", "")) if found else []
        return max(map(int, amounts), default=0)

    @property
    def record(self) -> str:
        """The application record's path under the job-search folder, or ''."""
        found = _RECORD.search(self.notes)
        return found[1] if found else ""

    @property
    def is_open(self) -> bool:
        """True when the run couldn't complete it but the owner still might."""
        if self.status in _DONE or self.status.startswith("flagged-"):
            return False
        return not _CLOSED.search(self.notes) and "in progress" not in self.notes

    @property
    def reason(self) -> str:
        """Why it's where it is: the notes without tags and the record path."""
        text = _PAY.sub("", _PREF.sub("", _BOILERPLATE.sub("", self.notes)))
        return one_line(text, 300).strip(" ;")


def read_jobs(path: Path) -> list[Job]:
    """Every row, in file order ([] when there's no tracker yet).

    Raises:
        OSError, UnicodeDecodeError: It can't be read.
    """
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as file:
        return [_job(row) for row in csv.DictReader(file) if row.get("company")]


def _job(row: dict) -> Job:
    try:
        day = date.fromisoformat((row.get("date") or "").strip())
    except ValueError:
        day = None
    return Job(
        day=day,
        company=one_line(row.get("company"), 100),
        title=one_line(row.get("title"), 160),
        location=one_line(row.get("location"), 120),
        url=(row.get("url") or "").strip(),
        status=(row.get("status") or "").strip().lower(),
        notes=row.get("notes") or "",
    )
