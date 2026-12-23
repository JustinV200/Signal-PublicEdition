"""Read one company's job board (greenhouse, ashby, lever or workday) into plain jobs.

Ported from scan-boards.ps1. `get_json` is the only network call, and every reader
takes it as a parameter. A job is {title, location, url, text, posted}.
"""

import html
import json
import re
import urllib.request
from collections.abc import Callable
from datetime import datetime, timedelta

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64)"
WORKDAY_PAGE_SIZE = 20

GetJson = Callable[[str, str | None, int], object]


def get_json(url: str, body: str | None, timeout: int) -> object:
    """GET `url` (or POST `body` as JSON) and parse the reply as UTF-8 JSON.

    Raises:
        OSError: The request failed.
        ValueError: The reply wasn't UTF-8 JSON.
    """
    headers = {"User-Agent": USER_AGENT}
    if body is not None:
        headers["Content-Type"] = "application/json"
    data = None if body is None else body.encode()
    request = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8-sig"))


def board_jobs(board: dict, get: GetJson, timeout: int, searches: list[str]) -> list[dict]:
    """Every job on one boards.csv row.

    Raises:
        Exception: Anything from the network or an unexpected reply; the caller turns
            it into a warning.
    """
    ats = board["ats"].lower()
    token = board["token"]
    if ats == "greenhouse":
        url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"
        return [_greenhouse_job(job) for job in get(url, None, timeout)["jobs"]]
    if ats == "ashby":
        url = f"https://api.ashbyhq.com/posting-api/job-board/{token}"
        return [_ashby_job(job) for job in get(url, None, timeout)["jobs"]]
    if ats == "lever":
        url = f"https://api.lever.co/v0/postings/{token}?mode=json"
        return [_lever_job(job) for job in get(url, None, timeout)]
    if ats == "workday":
        return _workday_jobs(board, get, timeout, searches)
    raise ValueError(f"unknown ats '{board['ats']}'")


def posted_date(value: object) -> str:
    """A board's post date as yyyy-MM-dd (local), or '' when missing or unreadable.

    Takes an ISO date (Greenhouse, Ashby), epoch milliseconds (Lever) or Workday's
    "Posted Today" / "Posted Yesterday" / "Posted 30+ Days Ago".
    """
    text = "" if value is None else str(value)
    if not text:
        return ""
    if re.fullmatch(r"\d{10,}", text):
        return datetime.fromtimestamp(int(text) / 1000).strftime("%Y-%m-%d")
    days_ago = _days_ago(text)
    if days_ago is not None:
        return (datetime.now() - timedelta(days=days_ago)).strftime("%Y-%m-%d")
    try:
        return datetime.fromisoformat(text).astimezone().strftime("%Y-%m-%d")
    except ValueError:
        return ""


def _days_ago(text: str) -> int | None:
    if re.search("today", text, re.IGNORECASE):
        return 0
    if re.search("yesterday", text, re.IGNORECASE):
        return 1
    found = re.search(r"(\d+)\+?\s*days?\s+ago", text, re.IGNORECASE)
    return int(found[1]) if found else None


def _plain(markup: str) -> str:
    return re.sub(r"<[^>]+>", " ", markup)


def _join_places(places: list, workplace: str | None) -> str:
    """The named places, plus "Remote" when the workplace type says so.

    -Abroad then keeps "Toronto, Canada; Remote" from passing as a US remote role.
    """
    named = list(dict.fromkeys(place for place in places if place))
    is_remote = re.fullmatch("remote", workplace or "", re.IGNORECASE)
    if is_remote and not re.search("remote", " ".join(named), re.IGNORECASE):
        named.append("Remote")
    return "; ".join(named) if named else (workplace or "")


def _greenhouse_job(job: dict) -> dict:
    # content is HTML, itself HTML-escaped. first_published is the post date;
    # updated_at isn't used (any edit bumps it, so old roles look new).
    return {
        "title": job.get("title"),
        "location": (job.get("location") or {}).get("name") or "",
        "url": job.get("absolute_url"),
        "posted": posted_date(job.get("first_published")),
        "text": _plain(html.unescape(html.unescape(job.get("content") or ""))),
    }


def _ashby_job(job: dict) -> dict:
    # isRemote is unreliable; workplaceType says Remote when it is.
    secondary = [place.get("location") for place in job.get("secondaryLocations") or []]
    return {
        "title": job.get("title"),
        "location": _join_places([job.get("location"), *secondary], job.get("workplaceType")),
        "url": job.get("jobUrl"),
        "posted": posted_date(job.get("publishedAt")),
        "text": job.get("descriptionPlain"),
    }


def _lever_job(job: dict) -> dict:
    # The requirements sit in lists[] (HTML) and additionalPlain.
    categories = job.get("categories") or {}
    places = [categories.get("location"), *(categories.get("allLocations") or [])]
    parts = [job.get("descriptionPlain"), job.get("additionalPlain")]
    parts += [item.get("content") for item in job.get("lists") or []]
    return {
        "title": job.get("text"),
        "location": _join_places(places, job.get("workplaceType")),
        "url": job.get("hostedUrl"),
        "posted": posted_date(job.get("createdAt")),
        "text": _plain(html.unescape(" ".join(part or "" for part in parts))),
    }


def _workday_jobs(board: dict, get: GetJson, timeout: int, searches: list[str]) -> list[dict]:
    """Workday's search API: one page per search term, deduped by path.

    There is no description text, so the search box does the level's part.
    locationsText can be "3 Locations", so the path's first segment (the primary
    location) is added to the location.
    """
    token, site = board["token"], board.get("site") or ""
    host = f"{token}.{board.get('wd') or ''}.myworkdayjobs.com"
    api = f"https://{host}/wday/cxs/{token}/{site}/jobs"
    jobs: dict[str, dict] = {}
    for term in searches:
        body = {"appliedFacets": {}, "limit": WORKDAY_PAGE_SIZE, "offset": 0, "searchText": term}
        for job in get(api, json.dumps(body), timeout)["jobPostings"]:
            path = job["externalPath"]
            segments = path.split("/")
            primary = segments[2].replace("-", " ") if len(segments) > 2 else ""
            jobs.setdefault(
                path,
                {
                    "title": job.get("title"),
                    "location": f"{job.get('locationsText') or ''}; {primary}",
                    "url": f"https://{host}/{site}{path}",
                    "posted": posted_date(job.get("postedOn")),
                    "text": "",
                },
            )
    return list(jobs.values())
