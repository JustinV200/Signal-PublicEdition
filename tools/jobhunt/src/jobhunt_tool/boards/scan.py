"""Scan every board and write the candidates file the run reads.

Ported from scan-boards.ps1: same columns, order, file name and last line. A board
that fails to load is a warning, never fatal.
"""

import argparse
import csv
import sys
from datetime import datetime
from pathlib import Path

from jobhunt_tool import paths
from jobhunt_tool.boards import fetch, filters
from jobhunt_tool.boards.search_plan import fill_plan, make_plan
from jobhunt_tool.errors import Refused
from jobhunt_tool.settings import load_settings

COLUMNS = ("priority", "posted", "company", "title", "location", "url", "ats", "match")


def scan_boards(args: argparse.Namespace, get: fetch.GetJson = fetch.get_json) -> str:
    """Run a scan and return its summary line.

    Args:
        args: The `scan-boards` flags (boards, locations, abroad, tracker, out,
            timeout_s, grad_year).
        get: The network call; tests pass a fake.

    Raises:
        Refused: The patterns arrived as one comma-joined string.
        ConfigError: config.toml is broken or lacks the level or roles.
        OSError: The boards, a tracker or the output couldn't be opened.
    """
    # A shell turns 'a','b' into one string that matches nothing sensible. Refused
    # loudly, so a lone pattern can't contain a comma.
    if len(args.locations) == 1 and "," in args.locations[0]:
        raise Refused(
            f"-Locations arrived as one string ({args.locations[0]});"
            " pass each pattern as its own argument"
        )
    plan = fill_plan(make_plan(load_settings(paths.CONFIG_PATH)), args.grad_year)
    with open(args.boards, encoding="utf-8-sig", newline="") as file:
        boards = [
            row
            for row in csv.DictReader(file)
            if row.get("company") and row.get("ats") and row.get("token")
        ]
    trackers = [part for value in args.tracker for part in value.split(",") if part]
    rows, failed = _find_candidates(boards, filters.tracker_keys(trackers), plan, args, get)
    name = f"candidates-{datetime.now():%Y-%m-%d-%H%M}.csv"
    out = Path(args.out) if args.out else paths.LOGS_DIR / name
    _write(out, rows)
    return f"{len(rows)} candidates from {len(boards)} boards ({failed} failed) -> {out}"


def _find_candidates(
    boards: list[dict],
    seen: set[str],
    plan: dict,
    args: argparse.Namespace,
    get: fetch.GetJson,
) -> tuple[list[dict], int]:
    """The candidate rows and how many boards failed.

    Candidates join `seen`, so a job listed twice comes out once.
    """
    rows: list[dict] = []
    failed = 0
    for board in boards:
        try:
            jobs = fetch.board_jobs(board, get, args.timeout_s, plan["searches"])
        except Exception as error:  # any failure of one board must leave the rest scanned
            print(
                f"WARNING: board {board['company']} ({board['ats']}/{board['token']})"
                f" failed: {error}",
                file=sys.stderr,
            )
            failed += 1
            continue
        for job in jobs:
            row = _candidate(board, job, seen, plan, args)
            if row:
                rows.append(row)
    return rows, failed


def _candidate(
    board: dict, job: dict, seen: set[str], plan: dict, args: argparse.Namespace
) -> dict | None:
    if not job["url"]:
        return None  # nothing to apply on or dedupe by
    priority = filters.location_priority(job["location"], args.locations, args.abroad)
    reason = priority and filters.match_reason(job, plan)
    if not reason:
        return None
    keys = {filters.url_key(job["url"]), filters.name_key(board["company"], job["title"])}
    if keys & seen:
        return None
    seen |= keys
    return {
        "priority": priority,
        "posted": job["posted"],
        "company": board["company"],
        "title": job["title"],
        "location": job["location"],
        "url": job["url"],
        "ats": board["ats"],
        "match": reason,
    }


def _write(out: Path, rows: list[dict]) -> None:
    # Best location tier first, then newest first; undated rows go last in their tier.
    # Stable sorts, from the least important key to the most; '' (undated) is the oldest.
    rows.sort(key=lambda row: row["company"].lower())
    rows.sort(key=lambda row: row["posted"], reverse=True)
    rows.sort(key=lambda row: row["priority"])
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, COLUMNS, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(rows)
