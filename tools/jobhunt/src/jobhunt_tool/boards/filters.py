"""Which jobs are candidates, where they rank, and which were already applied to.

Ported from scan-boards.ps1. The title and text patterns come from search_plan.py. Every
match ignores case, as in PowerShell.
"""

import csv
import re


def match_reason(job: dict, plan: dict) -> str | None:
    """'title' or 'desc: <phrase>' for a candidate, else None.

    `plan` is a filled search plan. A text it refuses rules a job out whatever its title says.
    """
    title, text = job["title"] or "", job["text"] or ""
    if plan["exclude"] and _has(plan["exclude"], title):
        return None
    if not _has(plan["include"], title):
        return None
    if plan["refuse"]:
        asked = re.sub(plan["refuse_skip"], "~", text, flags=re.IGNORECASE)
        if _has(plan["refuse"], asked):
            return None
    if not (plan["title_level"] or plan["text_level"]):
        return "title"
    if plan["title_level"] and _has(plan["title_level"], title):
        return "title"
    found = plan["text_level"] and re.search(plan["text_level"], text, re.IGNORECASE)
    return f"desc: {found[0]}" if found else None


def location_priority(location: str, patterns: list[str], abroad: str) -> int:
    """1-based index of the first pattern the location matches, or 0.

    A location naming a place abroad can't match by the word "remote".
    """
    if abroad and _has(abroad, location):
        location = re.sub("remote", "", location, flags=re.IGNORECASE)
    return next((i for i, pattern in enumerate(patterns, 1) if _has(pattern, location)), 0)


def url_key(url: str) -> str:
    """The runbook's url key: lowercase, no trailing slash, no query except gh_jid."""
    lower = url.lower()
    job_id = re.search(r"[?&]gh_jid=(\d+)", lower)
    bare = re.sub(r"[?#].*$", "", lower).rstrip("/")
    return bare + (f"?gh_jid={job_id[1]}" if job_id else "")


def name_key(company: str, title: str) -> str:
    """Company and title with case, spaces and punctuation ignored."""
    return re.sub(r"[^\w|]|_", "", f"{company}|{title}".lower())


def tracker_keys(paths: list[str]) -> set[str]:
    """Every url key and company+title key in the tracker CSVs.

    Raises:
        OSError: A tracker couldn't be read.
    """
    keys: set[str] = set()
    for path in paths:
        with open(path, encoding="utf-8-sig", newline="") as file:
            for row in csv.DictReader(file):
                if row.get("url"):
                    keys.add(url_key(row["url"]))
                keys.add(name_key(row.get("company") or "", row.get("title") or ""))
    return keys


def _has(pattern: str, text: str) -> bool:
    return re.search(pattern, text, re.IGNORECASE) is not None
