"""The job hunt page's Advanced facts: throwaway accounts, files, the last scan, the email count.

Reads only what the page shows. From `accounts.json` it takes the host, `status` and `updated` and
nothing else: the `email` and `password` of an entry are never read into a value.
"""

import csv
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from signal_console.server.tool_pages.desk._shared import count_lines, list_files, repo_path
from signal_console.server.tool_pages.desk.jobhunt.runs import logs_folder

JOB_SEARCH = ("life", "areas", "job-search")
APPLICATIONS_FILE = (*JOB_SEARCH, "applications.csv")
ACCOUNTS_FILE = ("tools", "jobhunt", ".state", "accounts.json")
JOBS_PROFILE = ("tools", "browser", ".profile-jobs")
HOST = re.compile(r"[a-z0-9.-]{1,253}")
ACCOUNT_STATUSES = ("created", "pending")
SCAN_NAME = re.compile(r"^candidates-(\d{4}-\d{2}-\d{2})-(\d{2})(\d{2})\.csv$")
# candidates-*.csv are the only CSVs in .logs; a few newest cover any stray file.
SCAN_LOOKBACK = 20
MAX_COUNT_BYTES = 20 * 1024 * 1024
ACCOUNTS_UNREADABLE = "accounts.json couldn't be read"


def _updated(entry: dict[str, Any]) -> str | None:
    """The entry's `updated` time as ISO 8601 to the second; None when missing or not a time."""
    value = entry.get("updated")
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value).isoformat(timespec="seconds")
    except ValueError:
        return None


def read_accounts(path: Path) -> tuple[list[dict[str, str | None]], str | None]:
    """(`[{host, status, updated}]`, an error or None). A missing file is no accounts."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [], None
    except (OSError, ValueError):
        return [], ACCOUNTS_UNREADABLE
    if not isinstance(data, dict):
        return [], ACCOUNTS_UNREADABLE
    accounts = [
        {"host": host, "status": entry["status"], "updated": _updated(entry)}
        for host, entry in data.items()
        if HOST.fullmatch(host)
        and isinstance(entry, dict)
        and entry.get("status") in ACCOUNT_STATUSES
    ]
    return accounts, None


def _csv_rows(path: Path) -> int:
    """The records in a CSV, less its header (0 when it can't be read)."""
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            return max(0, sum(1 for _ in csv.reader(handle)) - 1)
    except (OSError, UnicodeDecodeError, csv.Error):
        return 0


def _last_scan(folder: Path) -> dict[str, Any] | None:
    """The newest board scan's name, time (from the name) and row count."""
    files, _ = list_files(folder, ".csv", SCAN_LOOKBACK)
    for file in files:
        found = SCAN_NAME.match(file["name"])
        if found:
            lines = count_lines(folder / file["name"], MAX_COUNT_BYTES)
            return {
                "name": file["name"],
                "at": f"{found[1]} {found[2]}:{found[3]}",
                "rows": None if lines is None else max(0, lines - 1),
            }
    return None


def _emailed(path: Path) -> int:
    """How many postings emailed.txt lists (0 when it can't be read)."""
    try:
        return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
    except (OSError, UnicodeDecodeError):
        return 0


def read_extras(repo_root: Path) -> dict[str, Any]:
    """The 2.3 `advanced` part."""
    accounts, accounts_error = read_accounts(repo_root.joinpath(*ACCOUNTS_FILE))
    job_search = repo_root.joinpath(*JOB_SEARCH)
    logs = logs_folder(repo_root)
    applications = repo_root.joinpath(*APPLICATIONS_FILE)
    return {
        "accounts": accounts,
        "accounts_error": accounts_error,
        "applications": {
            "path": repo_path(repo_root, applications),
            "rows": _csv_rows(applications),
        },
        "paths": {
            "records": repo_path(repo_root, job_search / "applications"),
            "runbook": repo_path(repo_root, job_search / "runbook.md"),
            "profile": repo_path(repo_root, job_search / "profile.md"),
            "logs": repo_path(repo_root, logs),
        },
        "last_scan": _last_scan(logs),
        "emailed": _emailed(job_search / "emailed.txt"),
        "jobs_profile_present": repo_root.joinpath(*JOBS_PROFILE).is_dir(),
    }
