"""scan-boards on Linux: the tables of scan-boards.Tests.ps1, with a fake `get_json`."""

import argparse
import csv
import html
import re
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from jobhunt_tool import boards, paths
from jobhunt_tool.boards.filters import name_key
from jobhunt_tool.cli.helper_commands import add_helper_parsers
from jobhunt_tool.errors import Refused

# The test patterns of scan-boards.Tests.ps1.
LOCATIONS = ["springfield|shelbyville", r"remote(?![^;a-z]+(?!us\b|usa\b|united states)[a-z])"]
ABROAD = "canada|toronto"
HOME = "Springfield, IL"
GRADS = "New graduates welcome."

JOBS = [
    {"title": "Software Engineer, New Grad", "location": HOME, "text": "Build things."},
    {"title": "Senior Software Engineer", "location": HOME, "text": "New grads welcome."},
    {"title": "Software Engineer, New Grad", "location": "San Francisco, CA", "text": "x"},
    {
        "title": "Backend Engineer",
        "location": "Remote; San Francisco, CA",
        "text": "Great for new grads.",
        "age": 2,
    },
    {
        "title": "Platform Engineer",
        "location": HOME,
        "text": GRADS,
        "need": "Needs 3+ years of Go.",
    },
    {"title": "Data Engineer", "location": HOME, "text": GRADS, "need": "1-3+ years of SQL."},
    {
        "title": "Software Developer",
        "location": HOME,
        "text": GRADS,
        "need": "3 years of professional experience.",
    },
    {"title": "Quant Developer", "location": HOME, "text": GRADS, "need": "10+ years in markets."},
    {
        "title": "ML Engineer",
        "location": HOME,
        "text": GRADS,
        "need": "0-2 years of experience.",
        "age": 1,
    },
    # A range from zero doesn't hide the real requirement after it.
    {
        "title": "Web Developer",
        "location": HOME,
        "text": GRADS,
        "need": "0-2 years plus 3 years experience.",
    },
    {
        "title": "Infra Engineer, New Grad",
        "location": HOME,
        "text": "Build things.",
        "need": "3+ years of Linux.",
        "age": 0,
    },
    {"title": "AI Strategist, New Grad", "location": HOME, "text": "Build things."},
    {"title": "Recruiting Coordinator, New Grad", "location": HOME, "text": "Build things."},
    {
        "title": "Software Engineer, Early Career",
        "location": "Toronto, Canada",
        "workplace": "Remote",
        "text": "Build things.",
    },
    {
        "title": "Software Engineer, Junior",
        "location": HOME,
        "text": "Build things.",
        "no_url": True,
        "age": 30,
    },
]


def fake_job(ats: str, job: dict, index: int) -> dict:
    """One job in an ATS's shape; greenhouse urls differ only by gh_jid."""
    url = None if job.get("no_url") else f"https://example.com/{ats}/{index}"
    if ats == "greenhouse" and url:
        url = f"https://example.com/careers?gh_jid={index}"
    workplace = job.get("workplace", "OnSite")
    need = job.get("need", "")
    text = f"{job['text']} {need}"
    age = job.get("age")
    posted = None if age is None else datetime.now().astimezone() - timedelta(days=age)
    if ats == "greenhouse":
        return {
            "title": job["title"],
            "location": {"name": job["location"]},
            "absolute_url": url,
            "first_published": posted and posted.isoformat(),
            "content": html.escape(f"<p>{text}</p>"),
        }
    if ats == "ashby":
        return {
            "title": job["title"],
            "location": job["location"],
            "secondaryLocations": [],
            "workplaceType": workplace,
            "jobUrl": url,
            "descriptionPlain": text,
            "publishedAt": posted and posted.isoformat(),
        }
    if ats == "lever":
        return {
            "text": job["title"],
            "categories": {"location": job["location"], "allLocations": [job["location"]]},
            "workplaceType": workplace,
            "hostedUrl": url,
            "descriptionPlain": job["text"],
            "createdAt": posted and int(posted.timestamp() * 1000),
            "lists": [{"text": "Requirements", "content": f"<li>{need}</li>"}],
        }
    words = {None: None, 0: "Posted Today", 30: "Posted 30+ Days Ago"}
    where = re.sub(r"\W", "-", job["location"])
    return {
        "title": job["title"],
        "locationsText": job["location"],
        "externalPath": f"/job/{where}/x_{index}",
        "postedOn": words.get(age, f"Posted {age} Days Ago"),
    }


def fake_get(jobs: list = JOBS):
    """A get_json for every board; a url holding "broken" fails."""

    def get(url: str, _body: str | None, _timeout: int):
        if "broken" in url:
            raise OSError("connection refused")
        ats = next((name for name in ("greenhouse", "ashby", "lever") if name in url), "workday")
        made = [fake_job(ats, job, i) for i, job in enumerate(jobs, 1)]
        if ats == "lever":
            return made
        return {"jobPostings" if ats == "workday" else "jobs": made}

    return get


def scan(tmp_path: Path, rows: str, get=None, extra: tuple = (), locations=None, abroad=ABROAD):
    """Run a scan through the real parser; returns (candidate rows, summary line)."""
    (tmp_path / "boards.csv").write_text("company,ats,token,wd,site\n" + rows, encoding="utf-8-sig")
    parser = argparse.ArgumentParser()
    add_helper_parsers(parser.add_subparsers())
    out = tmp_path / "candidates.csv"
    args = parser.parse_args(
        ["scan-boards", "-Boards", str(tmp_path / "boards.csv"), "-Out", str(out)]
        + ["-Locations", *(locations or LOCATIONS), "-Abroad", abroad, *extra]
    )
    summary = boards.scan_boards(args, get or fake_get())
    with open(out, encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file)), summary


def days_ago(days: int) -> str:
    return (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")


WITH_TEXT = [
    f"1|desc: New graduates|ML Engineer|{days_ago(1)}",
    "1|title|Software Engineer, New Grad|",
    f"2|desc: new grads|Backend Engineer|{days_ago(2)}",
]
# Workday has no body text (Infra and the requirements rows stay) and always a url.
WORKDAY = [
    f"1|title|Infra Engineer, New Grad|{days_ago(0)}",
    f"1|title|Software Engineer, Junior|{days_ago(30)}",
    "1|title|Software Engineer, New Grad|",
]


@pytest.mark.parametrize(
    ("ats", "expected"),
    [("greenhouse", WITH_TEXT), ("ashby", WITH_TEXT), ("lever", WITH_TEXT), ("workday", WORKDAY)],
)
def test_keeps_new_grad_roles_sorted_by_tier_then_newest(tmp_path, ats, expected):
    rows, _ = scan(tmp_path, f"Acme,{ats},acme,wd5,External")
    got = [f"{r['priority']}|{r['match']}|{r['title']}|{r['posted']}" for r in rows]
    assert got == expected


def test_a_remote_workplace_type_makes_a_place_remote(tmp_path):
    job = {"title": "Software Engineer, New Grad", "location": "Austin, TX", "text": "x"}
    rows, _ = scan(tmp_path, "Acme,ashby,acme,,", fake_get([{**job, "workplace": "Remote"}]))
    assert [(r["priority"], r["location"]) for r in rows] == [("2", "Austin, TX; Remote")]


def test_drops_jobs_already_in_a_tracker_by_url_or_name(tmp_path):
    header = "date,company,title,location,url,ats,status,notes\n"
    first = tmp_path / "applications.csv"
    url = "https://EXAMPLE.com/careers/?ref=list&gh_jid=1"
    first.write_text(header + f"d,Other,Other role,,{url},greenhouse,applied,\n", encoding="utf-8")
    second = tmp_path / "owner-applied.csv"
    second.write_text(header + "d,ACME Inc,backend engineer,,,x,applied,\n", encoding="utf-8")
    rows, _ = scan(tmp_path, "Acme Inc,greenhouse,acme,,", extra=("-Tracker", f"{first},{second}"))
    assert [r["title"] for r in rows] == ["ML Engineer"]


def test_titles_in_other_scripts_are_different_jobs():
    keys = {name_key("Acme", "\u770b\u8b77\u5e2b"), name_key("Acme", "\u6559\u5e2b")}
    assert len(keys) == 2
    assert name_key("ACME, Inc.", "Nurse_(ICU)") == name_key("acme inc", "nurse icu")


def test_a_failing_board_is_a_warning_and_the_rest_are_scanned(tmp_path, capsys):
    rows, summary = scan(tmp_path, "Broken,ashby,broken,,\nAcme,lever,acme,,")
    assert {r["company"] for r in rows} == {"Acme"}
    assert summary.startswith("3 candidates from 2 boards (1 failed) -> ")
    assert "WARNING: board Broken (ashby/broken) failed" in capsys.readouterr().err


def test_no_candidates_still_writes_the_header_under_logs(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "LOGS_DIR", tmp_path / "logs")
    (tmp_path / "boards.csv").write_text("company,ats,token,wd,site\n", encoding="utf-8")
    args = argparse.Namespace(
        boards=str(tmp_path / "boards.csv"),
        locations=["x"],
        abroad="",
        tracker=[],
        out=None,
        timeout_s=1,
        grad_year=2027,
    )
    boards.scan_boards(args, fake_get())
    (out,) = (tmp_path / "logs").glob("candidates-*.csv")
    assert out.read_text("utf-8-sig").startswith('"priority","posted","company"')


def test_patterns_that_arrived_as_one_string_are_refused(tmp_path):
    with pytest.raises(Refused, match="one string"):
        scan(tmp_path, "Acme,ashby,acme,,", locations=["springfield,remote"])


# Made-up tiers, in the shape a runbook's scan command has them.
ELSEWHERE = (
    "canada|toronto|london|americas|ireland|france|emea|bengaluru|europe|montreal|waterloo|romania"
)
TIERS = [
    r"springfield|remote(?![^;a-z]+(?!us\b|usa\b|united states)[a-z])",
    r"shelbyville|capital city",
    r"(?<!north )ogdenville|, il\b",
]
# location, Ashby workplace type, expected priority (0 = dropped).
PLACES = [
    ("Remote", "", 1),
    ("Remote - US", "", 1),
    ("US Remote", "", 1),
    ("Remote; San Francisco, CA", "", 1),
    ("United States", "Remote", 1),
    ("Springfield; London", "", 1),
    ("London/Springfield", "", 1),
    ("Shelbyville, IL", "", 2),
    ("Capital City", "", 2),
    ("3 Locations; Ogdenville", "", 3),
    ("Aurora, IL", "", 3),
    ("Remote - Canada", "", 0),
    ("Canada (Remote)", "", 0),
    ("London, UK - Remote", "", 0),
    ("Remote - Americas", "", 0),
    ("Dublin, Ireland (Remote)", "", 0),
    ("Paris, France - Remote", "", 0),
    ("EMEA - Remote", "", 0),
    ("Bengaluru (Remote)", "", 0),
    ("Remote; Europe", "", 0),
    ("Toronto, Canada", "Remote", 0),
    ("Paris, France", "Remote", 0),
    ("Hamburg, DE", "", 0),
    ("Montreal, QC (Remote)", "", 0),
    ("Remote - Waterloo, ON", "", 0),
    ("Bucharest, Romania; Remote", "", 0),
    ("San Francisco, CA", "", 0),
    ("Denver, CO", "", 0),
    ("United States", "", 0),
    ("North Ogdenville", "", 0),
]


def test_location_patterns_put_each_place_in_its_tier(tmp_path):
    jobs = [
        {
            "title": f"Software Engineer, New Grad {i}",
            "location": location,
            "workplace": workplace,
            "text": "x",
        }
        for i, (location, workplace, _) in enumerate(PLACES)
    ]
    rows, _ = scan(
        tmp_path,
        "Acme,ashby,acme,,",
        fake_get(jobs),
        locations=TIERS,
        abroad=ELSEWHERE,
    )
    got = {r["title"]: int(r["priority"]) for r in rows}
    wrong = [
        f"{location} [{workplace}]"
        for i, (location, workplace, priority) in enumerate(PLACES)
        if got.get(f"Software Engineer, New Grad {i}", 0) != priority
    ]
    assert wrong == []
